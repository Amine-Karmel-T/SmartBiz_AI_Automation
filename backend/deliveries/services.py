from decimal import Decimal
import logging

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from commerce.models import Order, StockMovement
from commerce.services import apply_payment
from operations.models import Notification

from .models import CashRemittance, Delivery, DeliveryEvent


logger = logging.getLogger(__name__)


def _notify(company, recipient, title, message, path, target_id):
    if recipient:
        Notification.objects.create(
            company=company,
            recipient=recipient,
            kind=Notification.Kind.DELIVERY,
            title=title,
            message=message,
            target_path=path,
            target_id=target_id,
        )


def _delivery_code_message(delivery):
    conversation = getattr(delivery.order, 'source_conversation', None)
    language = getattr(conversation, 'language', 'fr') if conversation else 'fr'
    if language == 'mg':
        return (
            f"Efa eny an-dalana ny commande {delivery.order.number}. "
            f"Ny kaody fanamafisana homena ny mpanatitra rehefa voaray tsara ny entana dia: "
            f"{delivery.confirmation_code}. Aza omena azy mialoha ny fahatongavan'ny entana."
        )
    return (
        f"Votre commande {delivery.order.number} est en cours de livraison. "
        f"Le code à communiquer au livreur uniquement après réception et vérification du colis est : "
        f"{delivery.confirmation_code}."
    )


def send_confirmation_code_to_client(delivery):
    """Queue the confirmation code on the original WhatsApp/Messenger thread."""
    from communications.models import Message
    from communications.tasks import send_message_task

    conversation = getattr(delivery.order, 'source_conversation', None)
    if not conversation or not conversation.external_thread_id:
        return None
    existing = Message.objects.filter(
        conversation=conversation,
        direction='OUT',
        metadata__delivery_confirmation_id=delivery.id,
        metadata__confirmation_code=delivery.confirmation_code,
        status__in=['QUEUED', 'SENT', 'DELIVERED', 'READ', 'SIMULATED'],
    ).order_by('-created_at').first()
    if existing:
        return existing
    message = Message.objects.create(
        company=delivery.company,
        conversation=conversation,
        direction='OUT',
        sender_name='SmartBiz Livraison',
        body=_delivery_code_message(delivery),
        language=conversation.language,
        status='QUEUED',
        is_ai_generated=True,
        is_read=True,
        metadata={
            'automatic': True,
            'delivery_confirmation_id': delivery.id,
            'confirmation_code': delivery.confirmation_code,
            'order_id': delivery.order_id,
        },
    )
    transaction.on_commit(lambda: send_message_task.delay(message.id))
    return message


@transaction.atomic()
def create_delivery(*, company, creator, validated_data):
    order = Order.objects.select_for_update().get(
        company=company, pk=validated_data.pop('order_id')
    )
    if hasattr(order, 'delivery'):
        raise ValidationError('Une livraison existe déjà pour cette commande.')
    if order.status in {Order.Status.CANCELLED, Order.Status.REFUNDED}:
        raise ValidationError('Cette commande ne peut pas être livrée.')

    payment_mode = validated_data['payment_mode']
    if payment_mode == Delivery.PaymentMode.PREPAID and order.status not in {
        Order.Status.PAID, Order.Status.READY
    }:
        raise ValidationError('Une livraison prépayée exige un paiement complet.')
    if payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY and order.status not in {
        Order.Status.AWAITING_PAYMENT, Order.Status.PARTIAL, Order.Status.READY
    }:
        raise ValidationError('Cette commande n’est pas disponible pour le paiement à la livraison.')

    assigned_to = validated_data.get('assigned_to')
    if assigned_to and (
        assigned_to.company_id != company.id
        or assigned_to.role != User.Role.DELIVERY
        or not assigned_to.is_active
    ):
        raise ValidationError('Le livreur sélectionné ne fait pas partie de cette entreprise.')

    customer = order.customer
    delivery = Delivery.objects.create(
        company=company,
        order=order,
        recipient_name=validated_data.pop('recipient_name', '') or (customer.display_name if customer else ''),
        recipient_phone=validated_data.pop('recipient_phone', '') or (customer.phone if customer else ''),
        amount_to_collect=order.balance if payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY else Decimal('0'),
        collection_status=(
            Delivery.CollectionStatus.PENDING
            if payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY
            else Delivery.CollectionStatus.NONE
        ),
        **validated_data,
    )
    delivery.generate_confirmation_code()
    if delivery.assigned_to:
        delivery.status = Delivery.Status.ASSIGNED
        delivery.assigned_at = timezone.now()
    delivery.save()
    order.delivery_mode = 'LIVRAISON'
    order.status = Order.Status.READY
    order.save(update_fields=['delivery_mode', 'status', 'updated_at'])

    DeliveryEvent.objects.create(
        company=company,
        delivery=delivery,
        event_type='CREATED',
        label='Livraison créée',
        notes=f'Créée par {creator.get_full_name() or creator.username}',
        created_by=creator,
    )
    if delivery.assigned_to:
        _notify(
            company,
            delivery.assigned_to,
            'Nouvelle livraison affectée',
            f'{order.number} · {delivery.address}',
            f'/delivery?delivery={delivery.id}',
            delivery.id,
        )
    return delivery


@transaction.atomic()
def assign_delivery(*, delivery, courier, actor):
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    if courier.role != User.Role.DELIVERY or courier.company_id != delivery.company_id:
        raise ValidationError('Livreur invalide.')
    if delivery.status in {Delivery.Status.DELIVERED, Delivery.Status.CANCELLED}:
        raise ValidationError('Cette livraison est déjà clôturée.')
    delivery.assigned_to = courier
    delivery.status = Delivery.Status.ASSIGNED
    delivery.assigned_at = timezone.now()
    delivery.picked_up_at = None
    delivery.out_for_delivery_at = None
    delivery.delivered_at = None
    delivery.failure_reason = ''
    delivery.generate_confirmation_code()
    delivery.confirmation_attempts = 0
    delivery.last_confirmation_attempt_at = None
    delivery.confirmation_sent_at = None
    delivery.save()
    DeliveryEvent.objects.create(
        company=delivery.company,
        delivery=delivery,
        event_type='ASSIGNED',
        label='Livreur affecté',
        notes=courier.get_full_name() or courier.username,
        created_by=actor,
    )
    _notify(
        delivery.company,
        courier,
        'Nouvelle livraison affectée',
        f'{delivery.order.number} · {delivery.address}',
        f'/delivery?delivery={delivery.id}',
        delivery.id,
    )
    return delivery


@transaction.atomic()
def fail_delivery(*, delivery, courier, reason, latitude=None, longitude=None):
    """Clôture une tentative infructueuse sans fausser le stock ni la caisse.

    Une livraison échouée peut ensuite être réaffectée par l'agent. Pour un
    contre-remboursement, le stock sorti au moment de la prise en charge est
    remis en stock automatiquement.
    """
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    delivery.order  # Force load order
    if delivery.assigned_to_id != courier.id:
        raise ValidationError('Cette livraison ne vous est pas affectée.')
    if delivery.status not in {Delivery.Status.PICKED_UP, Delivery.Status.OUT_FOR_DELIVERY}:
        raise ValidationError('Cette livraison ne peut pas être déclarée en échec dans cet état.')
    if not str(reason or '').strip():
        raise ValidationError('Indiquez la raison de l’échec de livraison.')

    order = delivery.order
    if delivery.payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY and order.stock_deducted:
        for item in order.items.select_related('product'):
            if item.product.product_type == 'PRODUCT':
                movement = StockMovement.objects.create(
                    company=delivery.company,
                    product=item.product,
                    movement_type='IN',
                    quantity=item.quantity,
                    reference=f'RETOUR-{order.number}',
                    notes='Retour en stock après échec de livraison',
                    created_by=courier,
                )
                movement.apply()
        order.stock_deducted = False
        order.status = Order.Status.PARTIAL if order.amount_paid > 0 else Order.Status.AWAITING_PAYMENT
    else:
        order.status = Order.Status.READY
    order.save(update_fields=['stock_deducted', 'status', 'updated_at'])

    delivery.status = Delivery.Status.FAILED
    delivery.failure_reason = str(reason).strip()
    delivery.save(update_fields=['status', 'failure_reason', 'updated_at'])
    DeliveryEvent.objects.create(
        company=delivery.company,
        delivery=delivery,
        event_type='FAILED',
        label='Échec de livraison',
        notes=delivery.failure_reason,
        latitude=latitude,
        longitude=longitude,
        created_by=courier,
    )
    if order.agent:
        _notify(
            delivery.company,
            order.agent,
            'Livraison non aboutie',
            f'{order.number} · {delivery.failure_reason}',
            f'/deliveries?delivery={delivery.id}',
            delivery.id,
        )
    return delivery


@transaction.atomic()
def mark_picked_up(*, delivery, courier):
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    delivery.order  # Force load order
    if delivery.assigned_to_id != courier.id:
        raise ValidationError('Cette livraison ne vous est pas affectée.')
    if delivery.status not in {Delivery.Status.ASSIGNED, Delivery.Status.PENDING_ASSIGNMENT}:
        raise ValidationError('Le colis ne peut pas être récupéré dans cet état.')

    if delivery.payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY and not delivery.order.stock_deducted:
        for item in delivery.order.items.select_related('product'):
            if item.product.product_type == 'PRODUCT':
                movement = StockMovement.objects.create(
                    company=delivery.company,
                    product=item.product,
                    movement_type='OUT',
                    quantity=item.quantity,
                    reference=delivery.order.number,
                    notes='Sortie à la prise en charge du livreur (contre-remboursement)',
                    created_by=courier,
                )
                try:
                    movement.apply()
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
        delivery.order.stock_deducted = True
        delivery.order.save(update_fields=['stock_deducted', 'updated_at'])

    delivery.status = Delivery.Status.PICKED_UP
    delivery.picked_up_at = timezone.now()
    delivery.save(update_fields=['status', 'picked_up_at', 'updated_at'])
    DeliveryEvent.objects.create(
        company=delivery.company,
        delivery=delivery,
        event_type='PICKED_UP',
        label='Colis récupéré',
        created_by=courier,
    )
    return delivery


@transaction.atomic()
def start_delivery(*, delivery, courier, latitude=None, longitude=None):
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    delivery.order  # Force load order and related data
    if delivery.assigned_to_id != courier.id:
        raise ValidationError('Cette livraison ne vous est pas affectée.')
    if delivery.status != Delivery.Status.PICKED_UP:
        raise ValidationError('Récupérez d’abord le colis.')
    delivery.status = Delivery.Status.OUT_FOR_DELIVERY
    delivery.out_for_delivery_at = timezone.now()
    delivery.save(update_fields=['status', 'out_for_delivery_at', 'updated_at'])
    DeliveryEvent.objects.create(
        company=delivery.company,
        delivery=delivery,
        event_type='OUT_FOR_DELIVERY',
        label='Livraison en cours',
        latitude=latitude,
        longitude=longitude,
        created_by=courier,
    )
    if delivery.order.agent:
        _notify(
            delivery.company,
            delivery.order.agent,
            'Commande en cours de livraison',
            f'{delivery.order.number} est partie chez le client.',
            f'/orders?order={delivery.order_id}',
            delivery.order_id,
        )
    queued = send_confirmation_code_to_client(delivery)
    if queued:
        delivery.confirmation_sent_at = timezone.now()
        delivery.save(update_fields=['confirmation_sent_at', 'updated_at'])
    return delivery


def confirm_delivery(*, delivery, courier, data):
    validation_error = None
    result = None
    notifications = []
    with transaction.atomic():
        # Avoid locking nullable joined tables (order__invoice) which causes
        # Postgres error: FOR UPDATE cannot be applied to the nullable side
        # of an outer join. Only lock the delivery row and join the order.
        delivery = Delivery.objects.select_related('order').select_for_update().get(pk=delivery.pk)
        if delivery.assigned_to_id != courier.id:
            raise ValidationError('Cette livraison ne vous est pas affectée.')
        if delivery.status != Delivery.Status.OUT_FOR_DELIVERY:
            raise ValidationError('La livraison doit être en cours avant confirmation.')

        delivery.last_confirmation_attempt_at = timezone.now()
        if delivery.confirmation_attempts >= 8:
            delivery.save(update_fields=['last_confirmation_attempt_at', 'updated_at'])
            validation_error = 'Trop de tentatives. Demandez à l’agent de générer un nouveau code client.'
        elif not delivery.code_is_valid(data['confirmation_code']):
            delivery.confirmation_attempts += 1
            delivery.save(update_fields=['confirmation_attempts', 'last_confirmation_attempt_at', 'updated_at'])
            remaining = max(0, 8 - delivery.confirmation_attempts)
            validation_error = f'Code client invalide ou expiré. {remaining} tentative(s) restante(s).'
        else:
            delivery.confirmation_attempts += 1
            collected = Decimal(data.get('collected_amount') or 0)
            remittance = None
            if delivery.payment_mode == Delivery.PaymentMode.CASH_ON_DELIVERY:
                if collected != delivery.amount_to_collect:
                    raise ValidationError('Le montant collecté doit correspondre au montant à encaisser.')
                delivery.collected_amount = collected
                delivery.collection_status = Delivery.CollectionStatus.COLLECTED

                # Le champ delivery est unique. On le prend seul comme clé afin de
                # réutiliser proprement une remise créée par une ancienne version,
                # même si son entreprise avait été enregistrée de façon incohérente.
                remittance, created = CashRemittance.objects.get_or_create(
                    delivery=delivery,
                    defaults={
                        'company': delivery.company,
                        'courier': courier,
                        'amount': collected,
                        'status': CashRemittance.Status.PENDING,
                        'courier_reference': f'COD-{delivery.order.number}',
                    },
                )
                if not created:
                    changed_fields = []
                    if remittance.company_id != delivery.company_id:
                        remittance.company = delivery.company
                        changed_fields.append('company')
                    if remittance.courier_id != courier.id:
                        remittance.courier = courier
                        changed_fields.append('courier')
                    if remittance.status in {CashRemittance.Status.PENDING, CashRemittance.Status.REMITTED} and remittance.amount != collected:
                        remittance.amount = collected
                        changed_fields.append('amount')
                    if not remittance.courier_reference:
                        remittance.courier_reference = f'COD-{delivery.order.number}'
                        changed_fields.append('courier_reference')
                    if changed_fields:
                        remittance.save(update_fields=[*changed_fields, 'updated_at'])
                delivery.order.status = Order.Status.DELIVERED_AWAITING_REMITTANCE
            else:
                delivery.order.status = Order.Status.DELIVERED

            delivery.status = Delivery.Status.DELIVERED
            delivery.delivered_at = timezone.now()
            delivery.proof_note = data.get('proof_note', '')
            delivery.save()
            delivery.order.save(update_fields=['status', 'updated_at'])
            DeliveryEvent.objects.create(
                company=delivery.company,
                delivery=delivery,
                event_type='DELIVERED',
                label='Livraison confirmée par le client',
                notes=delivery.proof_note,
                latitude=data.get('latitude'),
                longitude=data.get('longitude'),
                created_by=courier,
            )

            if remittance is not None:
                for cashier in User.objects.filter(company=delivery.company, role=User.Role.CASHIER, is_active=True):
                    notifications.append((
                        delivery.company,
                        cashier,
                        'Espèces collectées par le livreur',
                        f'{delivery.order.number} · {int(collected):,} Ar à rapprocher'.replace(',', ' '),
                        f'/cashier/remittances?remittance={remittance.id}',
                        remittance.id,
                    ))
            elif delivery.order.agent:
                notifications.append((
                    delivery.company,
                    delivery.order.agent,
                    'Commande livrée',
                    f'{delivery.order.number} a été confirmée par le client.',
                    f'/orders?order={delivery.order_id}',
                    delivery.order_id,
                ))
            result = delivery
    if validation_error:
        raise ValidationError(validation_error)

    # Une notification secondaire ne doit jamais annuler une livraison déjà
    # confirmée. L'état métier est donc validé avant leur création.
    for notification in notifications:
        try:
            _notify(*notification)
        except Exception:
            logger.exception('Impossible de créer la notification de la livraison %s.', result.pk)
    return result


@transaction.atomic()
def declare_remittance(*, remittance, courier, notes=''):
    remittance = CashRemittance.objects.select_for_update().get(pk=remittance.pk)
    if remittance.courier_id != courier.id:
        raise ValidationError('Cette remise ne vous appartient pas.')
    if remittance.status != CashRemittance.Status.PENDING:
        raise ValidationError('Cette remise a déjà été déclarée.')
    remittance.status = CashRemittance.Status.REMITTED
    remittance.remitted_at = timezone.now()
    remittance.notes = notes
    remittance.save()
    remittance.delivery.collection_status = Delivery.CollectionStatus.REMITTED
    remittance.delivery.save(update_fields=['collection_status', 'updated_at'])
    return remittance


@transaction.atomic
def confirm_remittance(*, remittance, cashier, reference=''):
    remittance = CashRemittance.objects.select_related(
        'delivery', 'delivery__order'
    ).select_for_update().get(pk=remittance.pk)
    if remittance.status not in {CashRemittance.Status.PENDING, CashRemittance.Status.REMITTED}:
        raise ValidationError('Cette remise a déjà été traitée.')
    order = apply_payment(
        order=remittance.delivery.order,
        amount=remittance.amount,
        method='CASH',
        reference=reference or remittance.courier_reference,
        cashier=cashier,
    )
    remittance.status = CashRemittance.Status.CONFIRMED
    remittance.cashier = cashier
    remittance.cashier_reference = reference
    remittance.confirmed_at = timezone.now()
    remittance.save()
    remittance.delivery.collection_status = Delivery.CollectionStatus.CONFIRMED
    remittance.delivery.save(update_fields=['collection_status', 'updated_at'])
    return remittance, order

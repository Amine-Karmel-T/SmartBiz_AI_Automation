from datetime import date

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from accounts.models import User
from operations.models import Notification

from .models import Invoice, InvoiceItem, Order, Payment, StockMovement


def _next_invoice_number(company) -> str:
    sequence = Invoice.objects.filter(company=company).count() + 1
    number = f'FAC-{date.today().year}-{sequence:06d}'
    while Invoice.objects.filter(company=company, number=number).exists():
        sequence += 1
        number = f'FAC-{date.today().year}-{sequence:06d}'
    return number


@transaction.atomic()
def prepare_order_for_payment(*, order: Order, actor=None, notify_cashiers: bool = True) -> Order:
    """Create the invoice and move a validated draft order to the payment queue.

    This is shared by the manual agent flow and the conversational assistant so both
    paths apply the same business rules and remain idempotent.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    # Manually load customer after the lock
    order.customer  # Force load of the customer relationship
    if order.status not in {Order.Status.DRAFT, Order.Status.SENT_TO_CASHIER}:
        if order.invoice_id and order.status in {
            Order.Status.AWAITING_PAYMENT, Order.Status.PUSH_PENDING, Order.Status.PARTIAL,
            Order.Status.PAID, Order.Status.READY, Order.Status.DELIVERED,
        }:
            return order
        raise ValidationError('Cette commande ne peut pas être préparée pour le paiement.')
    if not order.items.exists():
        raise ValidationError('La commande ne contient aucun article.')
    customer = order.customer
    if customer is None:
        from crm.models import Customer
        customer, _ = Customer.objects.get_or_create(
            company=order.company, code='CLIENT-SANS-IDENTITE', defaults={'preferred_language': 'fr'}
        )
        order.customer = customer
    invoice = order.invoice if order.invoice_id else Invoice.objects.create(
        company=order.company,
        customer=customer,
        number=_next_invoice_number(order.company),
        issue_date=date.today(),
        status='SENT',
        discount=order.discount,
        notes=f'Commande {order.number}',
    )
    if not invoice.items.exists():
        for item in order.items.select_related('product'):
            InvoiceItem.objects.create(
                invoice=invoice, product=item.product, description=item.description,
                quantity=item.quantity, unit_price=item.unit_price,
            )
    invoice.recalculate()
    order.invoice = invoice
    order.status = Order.Status.AWAITING_PAYMENT
    order.save(update_fields=['customer', 'invoice', 'status', 'updated_at'])
    if notify_cashiers:
        actor_name = (actor.get_full_name() or actor.username) if actor else 'Assistant IA'
        for cashier in User.objects.filter(company=order.company, role=User.Role.CASHIER, is_active=True):
            Notification.objects.get_or_create(
                company=order.company, recipient=cashier, kind=Notification.Kind.CASHIER_ORDER,
                target_id=order.id,
                defaults={
                    'title': 'Nouvelle commande à encaisser',
                    'message': f'{order.number} · {int(order.total):,} Ar · {actor_name}'.replace(',', ' '),
                    'target_path': f'/cashier?order={order.id}',
                },
            )
    return order


@transaction.atomic()
def apply_payment(*, order: Order, amount, method: str, reference: str, cashier) -> Order:
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in {
        Order.Status.AWAITING_PAYMENT,
        Order.Status.PARTIAL,
        Order.Status.PUSH_PENDING,
        Order.Status.DELIVERED_AWAITING_REMITTANCE,
    }:
        raise ValidationError('Cette commande n’est pas disponible à l’encaissement.')
    if not order.invoice_id:
        raise ValidationError('Aucune facture n’est liée à cette commande.')

    invoice = Invoice.objects.select_for_update().get(pk=order.invoice_id)
    if amount > invoice.balance:
        raise ValidationError('Le montant dépasse le reste à payer.')
    if amount <= 0:
        raise ValidationError('Le montant doit être supérieur à zéro.')

    Payment.objects.create(
        company=order.company,
        invoice=invoice,
        amount=amount,
        paid_at=timezone.now(),
        method=method,
        reference=reference,
        notes=f'Encaissement de {order.number}',
    )
    invoice.recalculate()
    order.cashier = cashier
    order.amount_paid = invoice.amount_paid

    if invoice.status == 'PAID':
        delivery_already_done = False
        try:
            delivery_already_done = order.delivery.status == 'DELIVERED'
        except Exception:
            delivery_already_done = False
        order.status = Order.Status.DELIVERED if delivery_already_done else Order.Status.PAID
        order.paid_at = timezone.now()
        order.receipt_number = order.receipt_number or f'REC-{date.today().year}-{order.id:06d}'
        if not order.stock_deducted:
            for item in order.items.select_related('product'):
                if item.product.product_type == 'PRODUCT':
                    movement = StockMovement.objects.create(
                        company=order.company,
                        product=item.product,
                        movement_type='OUT',
                        quantity=item.quantity,
                        reference=order.number,
                        notes='Sortie automatique après paiement',
                        created_by=cashier,
                    )
                    try:
                        movement.apply()
                    except ValueError as exc:
                        raise ValidationError(str(exc)) from exc
            order.stock_deducted = True
    else:
        order.status = Order.Status.PARTIAL

    order.save(
        update_fields=[
            'cashier',
            'amount_paid',
            'status',
            'paid_at',
            'receipt_number',
            'stock_deducted',
            'updated_at',
        ]
    )

    if order.agent:
        Notification.objects.create(
            company=order.company,
            recipient=order.agent,
            kind=Notification.Kind.PAYMENT,
            title='Paiement reçu',
            message=f'{order.number} a été encaissée à hauteur de {int(amount):,} Ar.'.replace(',', ' '),
            target_path=f'/orders?order={order.id}',
            target_id=order.id,
        )

    for manager in User.objects.filter(company=order.company, role='MANAGER', is_active=True):
        Notification.objects.create(
            company=order.company,
            recipient=manager,
            kind=Notification.Kind.PAYMENT,
            title='Nouvel encaissement',
            message=f'{order.number} : {int(amount):,} Ar encaissés.'.replace(',', ' '),
            target_path='/finance/transactions',
            target_id=order.id,
        )
    return order

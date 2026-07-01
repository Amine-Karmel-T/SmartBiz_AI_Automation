from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import User
from core.permissions import IsCompanyMember
from core.viewsets import TenantModelViewSet

from .models import CashRemittance, Delivery
from .serializers import (
    CashRemittanceSerializer,
    ConfirmDeliverySerializer,
    CreateDeliverySerializer,
    DeliverySerializer,
    FailDeliverySerializer,
)
from .services import (
    assign_delivery,
    confirm_delivery,
    confirm_remittance,
    create_delivery,
    declare_remittance,
    fail_delivery,
    mark_picked_up,
    start_delivery,
    send_confirmation_code_to_client,
)


class DeliveryViewSet(TenantModelViewSet):
    queryset = Delivery.objects.select_related(
        'order', 'order__customer', 'assigned_to'
    ).prefetch_related('order__items__product', 'events').all()
    serializer_class = DeliverySerializer
    permission_classes = [IsCompanyMember]
    search_fields = ['order__number', 'recipient_name', 'recipient_phone', 'address', 'city']
    ordering_fields = ['created_at', 'delivered_at', 'status']

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role == User.Role.DELIVERY:
            queryset = queryset.filter(assigned_to=self.request.user)
        status_value = self.request.query_params.get('status')
        if status_value:
            queryset = queryset.filter(status=status_value)
        active = self.request.query_params.get('active')
        if active == '1':
            queryset = queryset.exclude(
                status__in=[Delivery.Status.DELIVERED, Delivery.Status.CANCELLED, Delivery.Status.FAILED]
            )
        return queryset

    def create(self, request, *args, **kwargs):
        if request.user.role != User.Role.AGENT and not request.user.is_superuser:
            raise PermissionDenied('Seul l’agent commercial peut préparer une livraison.')
        serializer = CreateDeliverySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delivery = create_delivery(
            company=request.user.company,
            creator=request.user,
            validated_data=dict(serializer.validated_data),
        )
        return Response(DeliverySerializer(delivery, context={'request': request}).data, status=201)

    @action(detail=False, methods=['get'], url_path='couriers')
    def couriers(self, request):
        if request.user.role != User.Role.AGENT and not request.user.is_superuser:
            raise PermissionDenied('Liste réservée à l’agent commercial.')
        rows = User.objects.filter(
            company=request.user.company, role=User.Role.DELIVERY, is_active=True
        ).values('id', 'username', 'first_name', 'last_name')
        return Response(list(rows))

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        if request.user.role != User.Role.AGENT and not request.user.is_superuser:
            raise PermissionDenied('Vous ne pouvez pas affecter un livreur.')
        courier_id = request.data.get('courier_id')
        courier = User.objects.filter(
            id=courier_id,
            company=request.user.company,
            role=User.Role.DELIVERY,
            is_active=True,
        ).first()
        if not courier:
            raise ValidationError('Livreur introuvable.')
        delivery = assign_delivery(delivery=self.get_object(), courier=courier, actor=request.user)
        return Response(DeliverySerializer(delivery, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='picked-up')
    def picked_up(self, request, pk=None):
        if request.user.role != User.Role.DELIVERY:
            raise PermissionDenied('Action réservée au livreur.')
        delivery = mark_picked_up(delivery=self.get_object(), courier=request.user)
        return Response(DeliverySerializer(delivery, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='start')
    def start(self, request, pk=None):
        if request.user.role != User.Role.DELIVERY:
            raise PermissionDenied('Action réservée au livreur.')
        delivery = start_delivery(
            delivery=self.get_object(),
            courier=request.user,
            latitude=request.data.get('latitude'),
            longitude=request.data.get('longitude'),
        )
        return Response(DeliverySerializer(delivery, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='confirm')
    def confirm(self, request, pk=None):
        if request.user.role != User.Role.DELIVERY:
            raise PermissionDenied('Action réservée au livreur.')
        serializer = ConfirmDeliverySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delivery = confirm_delivery(
            delivery=self.get_object(), courier=request.user, data=serializer.validated_data
        )
        return Response(DeliverySerializer(delivery, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='fail')
    def fail(self, request, pk=None):
        if request.user.role != User.Role.DELIVERY:
            raise PermissionDenied('Action réservée au livreur.')
        serializer = FailDeliverySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delivery = fail_delivery(
            delivery=self.get_object(),
            courier=request.user,
            reason=serializer.validated_data['reason'],
            latitude=serializer.validated_data.get('latitude'),
            longitude=serializer.validated_data.get('longitude'),
        )
        return Response(DeliverySerializer(delivery, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='declare-remittance')
    def declare_cash_remittance(self, request, pk=None):
        if request.user.role != User.Role.DELIVERY:
            raise PermissionDenied('Action réservée au livreur.')
        delivery = self.get_object()
        try:
            remittance = delivery.cash_remittance
        except CashRemittance.DoesNotExist as exc:
            raise ValidationError('Aucune remise d’espèces pour cette livraison.') from exc
        remittance = declare_remittance(
            remittance=remittance, courier=request.user, notes=request.data.get('notes', '')
        )
        return Response(CashRemittanceSerializer(remittance).data)

    @action(detail=True, methods=['post'], url_path='resend-code')
    def resend_code(self, request, pk=None):
        if request.user.role != User.Role.AGENT and not request.user.is_superuser:
            raise PermissionDenied('Action réservée à l’agent commercial.')
        from django.db import transaction
        from django.utils import timezone
        with transaction.atomic():
            # Only select the order; source_conversation may be null and would
            # create an OUTER JOIN that cannot be locked with FOR UPDATE on Postgres.
            delivery = Delivery.objects.select_related('order').select_for_update().get(pk=self.get_object().pk)
            rotate = str(request.data.get('rotate', '1')).lower() not in {'0', 'false', 'no'}
            if rotate or not delivery.confirmation_code:
                delivery.generate_confirmation_code()
            delivery.confirmation_attempts = 0
            delivery.last_confirmation_attempt_at = None
            delivery.save(update_fields=[
                'confirmation_code', 'confirmation_expires_at', 'confirmation_attempts',
                'last_confirmation_attempt_at', 'updated_at',
            ])
            queued = send_confirmation_code_to_client(delivery)
            if queued:
                delivery.confirmation_sent_at = timezone.now()
                delivery.save(update_fields=['confirmation_sent_at', 'updated_at'])
        return Response({
            'ok': bool(queued),
            'detail': 'Code envoyé au client.' if queued else 'Aucune conversation WhatsApp/Messenger réelle liée à cette commande.',
            'expires_at': delivery.confirmation_expires_at,
        }, status=200 if queued else 409)

    @action(detail=True, methods=['get'], url_path='client-code')
    def client_code(self, request, pk=None):
        delivery = self.get_object()
        if request.user.role != User.Role.AGENT and not request.user.is_superuser:
            raise PermissionDenied('Code réservé à l’agent commercial.')
        return Response(
            {
                'delivery_id': delivery.id,
                'order_number': delivery.order.number,
                'confirmation_code': delivery.confirmation_code,
                'expires_at': delivery.confirmation_expires_at,
            }
        )


class CashRemittanceViewSet(TenantModelViewSet):
    queryset = CashRemittance.objects.select_related(
        'delivery', 'delivery__order', 'courier', 'cashier'
    ).all()
    serializer_class = CashRemittanceSerializer
    permission_classes = [IsCompanyMember]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role == User.Role.DELIVERY:
            return queryset.filter(courier=self.request.user)
        if self.request.user.role in {User.Role.CASHIER, User.Role.MANAGER} or self.request.user.is_superuser:
            return queryset
        return queryset.none()

    @action(detail=True, methods=['post'], url_path='confirm')
    def confirm_cash(self, request, pk=None):
        if request.user.role != User.Role.CASHIER and not request.user.is_superuser:
            raise PermissionDenied('Seule la caisse peut confirmer une remise.')
        remittance, order = confirm_remittance(
            remittance=self.get_object(),
            cashier=request.user,
            reference=request.data.get('reference', ''),
        )
        return Response(
            {
                'remittance': CashRemittanceSerializer(remittance).data,
                'order_status': order.status,
                'receipt_number': order.receipt_number,
            }
        )

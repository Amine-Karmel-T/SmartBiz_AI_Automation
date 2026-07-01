import secrets
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import TenantModel


class Delivery(TenantModel):
    class Status(models.TextChoices):
        PENDING_ASSIGNMENT = 'PENDING_ASSIGNMENT', 'À affecter'
        ASSIGNED = 'ASSIGNED', 'Affectée'
        PICKED_UP = 'PICKED_UP', 'Colis récupéré'
        OUT_FOR_DELIVERY = 'OUT_FOR_DELIVERY', 'En cours de livraison'
        DELIVERED = 'DELIVERED', 'Livrée'
        FAILED = 'FAILED', 'Échec de livraison'
        CANCELLED = 'CANCELLED', 'Annulée'

    class PaymentMode(models.TextChoices):
        PREPAID = 'PREPAID', 'Déjà payée'
        CASH_ON_DELIVERY = 'CASH_ON_DELIVERY', 'Paiement à la livraison'

    class CollectionStatus(models.TextChoices):
        NONE = 'NONE', 'Aucun encaissement'
        PENDING = 'PENDING', 'À encaisser'
        COLLECTED = 'COLLECTED', 'Collecté par le livreur'
        REMITTED = 'REMITTED', 'Remis à la caisse'
        CONFIRMED = 'CONFIRMED', 'Validé par la caisse'

    order = models.OneToOneField(
        'commerce.Order', on_delete=models.CASCADE, related_name='delivery'
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deliveries',
    )
    status = models.CharField(
        max_length=35, choices=Status.choices, default=Status.PENDING_ASSIGNMENT
    )
    payment_mode = models.CharField(
        max_length=30, choices=PaymentMode.choices, default=PaymentMode.PREPAID
    )
    collection_status = models.CharField(
        max_length=20, choices=CollectionStatus.choices, default=CollectionStatus.NONE
    )

    recipient_name = models.CharField(max_length=180, blank=True)
    recipient_phone = models.CharField(max_length=40, blank=True)
    address = models.TextField()
    city = models.CharField(max_length=120, blank=True)
    landmark = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    instructions = models.TextField(blank=True)

    amount_to_collect = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    collected_amount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    delivery_fee = models.DecimalField(max_digits=14, decimal_places=0, default=0)

    confirmation_code = models.CharField(max_length=6, blank=True)
    confirmation_expires_at = models.DateTimeField(null=True, blank=True)
    confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    confirmation_attempts = models.PositiveSmallIntegerField(default=0)
    last_confirmation_attempt_at = models.DateTimeField(null=True, blank=True)
    proof_note = models.TextField(blank=True)
    failure_reason = models.TextField(blank=True)

    assigned_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    out_for_delivery_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['company', 'status']),
            models.Index(fields=['assigned_to', 'status']),
            models.Index(fields=['collection_status']),
        ]

    def generate_confirmation_code(self):
        self.confirmation_code = f'{secrets.randbelow(1_000_000):06d}'
        self.confirmation_expires_at = timezone.now() + timezone.timedelta(hours=24)

    def code_is_valid(self, value: str) -> bool:
        return bool(
            value
            and self.confirmation_code
            and secrets.compare_digest(str(value).strip(), self.confirmation_code)
            and self.confirmation_expires_at
            and self.confirmation_expires_at >= timezone.now()
        )

    @property
    def balance_to_collect(self):
        return max(Decimal('0'), self.amount_to_collect - self.collected_amount)

    def __str__(self):
        return f'Livraison {self.order.number}'


class DeliveryEvent(TenantModel):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name='events')
    event_type = models.CharField(max_length=60)
    label = models.CharField(max_length=180)
    notes = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='delivery_events',
    )

    class Meta:
        ordering = ['created_at']


class CashRemittance(TenantModel):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'En attente de remise'
        REMITTED = 'REMITTED', 'Remise déclarée'
        CONFIRMED = 'CONFIRMED', 'Validée par la caisse'
        REJECTED = 'REJECTED', 'Refusée'

    delivery = models.OneToOneField(
        Delivery, on_delete=models.CASCADE, related_name='cash_remittance'
    )
    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='cash_remittances',
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cash_remittances_confirmed',
    )
    amount = models.DecimalField(max_digits=14, decimal_places=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    courier_reference = models.CharField(max_length=100, blank=True)
    cashier_reference = models.CharField(max_length=100, blank=True)
    remitted_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']

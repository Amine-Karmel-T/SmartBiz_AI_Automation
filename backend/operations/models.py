from django.conf import settings
from django.db import models
from core.models import TenantModel


class Task(TenantModel):
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ('TODO', 'À faire'),
            ('IN_PROGRESS', 'En cours'),
            ('WAITING', 'En attente'),
            ('DONE', 'Terminée'),
            ('CANCELLED', 'Annulée'),
        ],
        default='TODO',
    )
    priority = models.CharField(
        max_length=20,
        choices=[('LOW', 'Faible'), ('NORMAL', 'Normale'), ('HIGH', 'Élevée'), ('URGENT', 'Urgente')],
        default='NORMAL',
    )
    due_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
    )
    customer = models.ForeignKey(
        'crm.Customer', on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks'
    )
    opportunity = models.ForeignKey(
        'crm.Opportunity', on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks'
    )

    def __str__(self):
        return self.title


class Notification(TenantModel):
    class Kind(models.TextChoices):
        AI_ORDER = 'AI_ORDER', 'Commande confirmée par IA'
        CASHIER_ORDER = 'CASHIER_ORDER', 'Commande à encaisser'
        PAYMENT = 'PAYMENT', 'Paiement reçu'
        MESSAGE = 'MESSAGE', 'Nouveau message'
        ALERT = 'ALERT', 'Alerte'
        INFO = 'INFO', 'Information'
        DELIVERY = 'DELIVERY', 'Livraison'
        DELIVERY_CASH = 'DELIVERY_CASH', 'Remise espèces livreur'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='smartbiz_notifications',
    )
    kind = models.CharField(max_length=30, choices=Kind.choices, default=Kind.INFO)
    title = models.CharField(max_length=180)
    message = models.CharField(max_length=500, blank=True)
    target_path = models.CharField(max_length=250, blank=True)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'{self.recipient}: {self.title}'

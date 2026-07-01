from django.conf import settings
from django.db import models
from core.models import TenantModel


CHANNELS = [('WHATSAPP', 'WhatsApp'), ('MESSENGER', 'Messenger')]


class ChannelIntegration(TenantModel):
    channel = models.CharField(max_length=20, choices=CHANNELS)
    name = models.CharField(max_length=120)
    external_id = models.CharField(max_length=180, blank=True)
    credentials = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False)
    test_mode = models.BooleanField(default=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ['channel', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['company', 'channel', 'external_id'],
                condition=~models.Q(external_id=''),
                name='unique_company_channel_external_id',
            )
        ]


class Conversation(TenantModel):
    channel = models.CharField(max_length=20, choices=CHANNELS)
    external_thread_id = models.CharField(max_length=180, blank=True)
    customer = models.ForeignKey(
        'crm.Customer', on_delete=models.SET_NULL, null=True, blank=True, related_name='conversations'
    )
    title = models.CharField(max_length=180, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[('OPEN', 'Ouverte'), ('PENDING', 'En attente'), ('CLOSED', 'Fermée')],
        default='OPEN',
    )
    mode = models.CharField(
        max_length=20,
        choices=[('AUTOMATIC', 'IA automatique'), ('HUMAN', 'Humain')],
        default='AUTOMATIC',
    )
    ai_enabled = models.BooleanField(default=True)
    language = models.CharField(max_length=5, default='fr')
    last_intent = models.CharField(max_length=40, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    last_message_at = models.DateTimeField(null=True, blank=True)
    last_inbound_at = models.DateTimeField(null=True, blank=True)
    last_outbound_at = models.DateTimeField(null=True, blank=True)
    automation_error = models.TextField(blank=True)
    context = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-last_message_at', '-created_at']
        indexes = [
            models.Index(fields=['company', 'channel', 'external_thread_id']),
            models.Index(fields=['company', '-last_message_at']),
        ]


class Message(TenantModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    direction = models.CharField(max_length=10, choices=[('IN', 'Entrant'), ('OUT', 'Sortant')])
    sender_name = models.CharField(max_length=150, blank=True)
    body = models.TextField()
    content_type = models.CharField(max_length=30, default='TEXT')
    media_url = models.URLField(blank=True)
    media_mime_type = models.CharField(max_length=120, blank=True)
    language = models.CharField(max_length=5, default='fr')
    intent = models.CharField(max_length=40, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, default='RECEIVED')
    external_id = models.CharField(max_length=180, blank=True)
    is_ai_generated = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['conversation', 'direction', 'is_read']),
            models.Index(fields=['company', 'external_id']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['company', 'external_id'],
                condition=~models.Q(external_id=''),
                name='unique_company_external_message',
            )
        ]

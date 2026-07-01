from django.conf import settings
from django.db import models
from core.models import TenantModel


class ContactBase(TenantModel):
    # Tous les champs d'identité sont facultatifs : une vente comptoir ou une
    # conversation Messenger peut exister sans demander les données privées.
    first_name = models.CharField(max_length=100, blank=True, default='')
    last_name = models.CharField(max_length=100, blank=True, default='')
    business_name = models.CharField(max_length=160, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    phone = models.CharField(max_length=40, blank=True, default='')
    address = models.TextField(blank=True, default='')
    city = models.CharField(max_length=100, blank=True, default='')
    preferred_language = models.CharField(max_length=5, default='fr')
    tags = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True, default='')
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        abstract = True

    @property
    def display_name(self):
        full_name = f'{self.first_name} {self.last_name}'.strip()
        return full_name or self.business_name or self.phone or 'Client sans identité'


class Customer(ContactBase):
    code = models.CharField(max_length=60, blank=True, default='')
    is_active = models.BooleanField(default=True)
    marketing_consent = models.BooleanField(default=False)

    def __str__(self):
        return self.display_name


class Lead(ContactBase):
    class Status(models.TextChoices):
        NEW = 'NEW', 'Nouveau'
        CONTACTED = 'CONTACTED', 'Contacté'
        QUALIFIED = 'QUALIFIED', 'Qualifié'
        WON = 'WON', 'Gagné'
        LOST = 'LOST', 'Perdu'

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    source = models.CharField(max_length=80, default='manual')
    score = models.PositiveSmallIntegerField(default=0)
    estimated_value = models.DecimalField(max_digits=14, decimal_places=0, default=0)

    def __str__(self):
        return self.display_name


class Opportunity(TenantModel):
    class Stage(models.TextChoices):
        NEW = 'NEW', 'Nouveau'
        CONTACTED = 'CONTACTED', 'Contacté'
        QUALIFIED = 'QUALIFIED', 'Qualifié'
        QUOTE = 'QUOTE', 'Devis envoyé'
        NEGOTIATION = 'NEGOTIATION', 'Négociation'
        WON = 'WON', 'Gagné'
        LOST = 'LOST', 'Perdu'

    title = models.CharField(max_length=180)
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, null=True, blank=True, related_name='opportunities'
    )
    lead = models.ForeignKey(
        Lead, on_delete=models.SET_NULL, null=True, blank=True, related_name='opportunities'
    )
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.NEW)
    amount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    probability = models.PositiveSmallIntegerField(default=20)
    expected_close = models.DateField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    notes = models.TextField(blank=True)

    def __str__(self):
        return self.title

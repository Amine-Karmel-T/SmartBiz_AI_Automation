from django.contrib.auth.models import AbstractUser
from django.db import models
from core.models import TimeStampedModel


class Company(TimeStampedModel):
    name = models.CharField(max_length=180)
    slug = models.SlugField(unique=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    logo = models.ImageField(upload_to='company-logos/', blank=True, null=True)
    currency = models.CharField(max_length=3, default='MGA')
    timezone = models.CharField(max_length=60, default='Indian/Antananarivo')
    language = models.CharField(max_length=5, default='fr')
    primary_color = models.CharField(max_length=20, default='#1a73e8')
    is_active = models.BooleanField(default=True)
    settings = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    class Role(models.TextChoices):
        AGENT = 'AGENT', 'Agent commercial'
        CASHIER = 'CASHIER', 'Caissier'
        MANAGER = 'MANAGER', 'Manager / Contrôleur'
        DELIVERY = 'DELIVERY', 'Livreur'

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='users',
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.AGENT)
    phone = models.CharField(max_length=40, blank=True)
    preferred_language = models.CharField(max_length=5, default='fr')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    def __str__(self):
        return self.get_full_name() or self.username

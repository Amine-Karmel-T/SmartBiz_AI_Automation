from decimal import Decimal

from django.conf import settings
from django.db import models, transaction
from django.db.models import Sum

from core.models import TenantModel


class Product(TenantModel):
    sku = models.CharField(max_length=60)
    barcode = models.CharField(max_length=80, blank=True)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    image_key = models.CharField(max_length=120, blank=True, default='generic')
    product_type = models.CharField(
        max_length=20,
        choices=[('PRODUCT', 'Produit'), ('SERVICE', 'Service')],
        default='PRODUCT',
    )
    sale_price = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    purchase_price = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    stock = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    low_stock_threshold = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    warranty_months = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['company', 'sku'], name='unique_company_sku')
        ]

    def __str__(self):
        return self.name


class StockMovement(TenantModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='movements')
    movement_type = models.CharField(
        max_length=20,
        choices=[('IN', 'Entrée'), ('OUT', 'Sortie'), ('ADJUST', 'Ajustement')],
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    applied = models.BooleanField(default=False)

    def apply(self):
        if self.applied:
            return
        with transaction.atomic():
            product = Product.objects.select_for_update().get(pk=self.product_id)
            if self.movement_type == 'IN':
                product.stock += self.quantity
            elif self.movement_type == 'OUT':
                if product.stock < self.quantity:
                    raise ValueError(f'Stock insuffisant pour {product.name}')
                product.stock -= self.quantity
            else:
                product.stock = self.quantity
            product.save(update_fields=['stock'])
            self.applied = True
            self.save(update_fields=['applied'])


class Quotation(TenantModel):
    customer = models.ForeignKey('crm.Customer', on_delete=models.PROTECT, related_name='quotations')
    number = models.CharField(max_length=40)
    status = models.CharField(
        max_length=20,
        choices=[
            ('DRAFT', 'Brouillon'),
            ('SENT', 'Envoyé'),
            ('ACCEPTED', 'Accepté'),
            ('REFUSED', 'Refusé'),
            ('EXPIRED', 'Expiré'),
        ],
        default='DRAFT',
    )
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    tax = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=0, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['company', 'number'], name='unique_company_quote_number')
        ]

    def recalculate(self):
        subtotal = sum((item.line_total for item in self.items.all()), Decimal('0'))
        self.subtotal = subtotal
        self.total = max(Decimal('0'), subtotal - self.discount + self.tax)
        self.save(update_fields=['subtotal', 'total', 'updated_at'])


class QuotationItem(models.Model):
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=0)

    @property
    def line_total(self):
        return self.quantity * self.unit_price


class Invoice(TenantModel):
    customer = models.ForeignKey('crm.Customer', on_delete=models.PROTECT, related_name='invoices')
    number = models.CharField(max_length=40)
    status = models.CharField(
        max_length=20,
        choices=[
            ('DRAFT', 'Brouillon'),
            ('SENT', 'Envoyée'),
            ('PARTIAL', 'Partiellement payée'),
            ('PAID', 'Payée'),
            ('OVERDUE', 'En retard'),
            ('CANCELLED', 'Annulée'),
        ],
        default='DRAFT',
    )
    issue_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    tax = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=0, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['company', 'number'], name='unique_company_invoice_number')
        ]

    @property
    def balance(self):
        return max(Decimal('0'), self.total - self.amount_paid)

    def recalculate(self):
        subtotal = sum((item.line_total for item in self.items.all()), Decimal('0'))
        paid = self.payments.aggregate(value=Sum('amount'))['value'] or Decimal('0')
        self.subtotal = subtotal
        self.total = max(Decimal('0'), subtotal - self.discount + self.tax)
        self.amount_paid = paid
        if self.total > 0 and paid >= self.total:
            self.status = 'PAID'
        elif paid > 0:
            self.status = 'PARTIAL'
        self.save(update_fields=['subtotal', 'total', 'amount_paid', 'status', 'updated_at'])

    def __str__(self):
        return self.number


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, null=True, blank=True)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=0)

    @property
    def line_total(self):
        return self.quantity * self.unit_price


class Payment(TenantModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=14, decimal_places=0)
    paid_at = models.DateTimeField()
    method = models.CharField(
        max_length=30,
        choices=[
            ('CASH', 'Espèces'),
            ('MVOLA', 'MVola'),
            ('ORANGE_MONEY', 'Orange Money'),
            ('AIRTEL_MONEY', 'Airtel Money'),
            ('BANK', 'Virement bancaire'),
            ('CARD', 'Carte'),
            ('CHEQUE', 'Chèque'),
            ('OTHER', 'Autre'),
        ],
        default='CASH',
    )
    reference = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)


class Order(TenantModel):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Brouillon à valider'
        SENT_TO_CASHIER = 'SENT_TO_CASHIER', 'Envoyée à la caisse'
        AWAITING_PAYMENT = 'AWAITING_PAYMENT', 'En attente de paiement'
        PUSH_PENDING = 'PUSH_PENDING', 'Validation mobile en cours'
        PARTIAL = 'PARTIAL', 'Partiellement payée'
        PAID = 'PAID', 'Payée'
        READY = 'READY', 'Prête'
        DELIVERED = 'DELIVERED', 'Livrée'
        DELIVERED_AWAITING_REMITTANCE = 'DELIVERED_AWAITING_REMITTANCE', 'Livrée, remise caisse en attente'
        CANCELLED = 'CANCELLED', 'Annulée'
        REFUNDED = 'REFUNDED', 'Remboursée'

    class Channel(models.TextChoices):
        STORE = 'STORE', 'Sur place'
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        MESSENGER = 'MESSENGER', 'Messenger'

    number = models.CharField(max_length=40)
    customer = models.ForeignKey(
        'crm.Customer',
        on_delete=models.PROTECT,
        related_name='orders',
        null=True,
        blank=True,
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders_created',
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders_cashed',
    )
    invoice = models.OneToOneField(
        Invoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order',
    )
    source_conversation = models.OneToOneField(
        'communications.Conversation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='generated_order',
    )
    status = models.CharField(max_length=40, choices=Status.choices, default=Status.DRAFT)
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.STORE)
    delivery_mode = models.CharField(max_length=60, default='RETRAIT', blank=True)
    notes = models.TextField(blank=True)
    ai_generated = models.BooleanField(default=False)
    ai_confirmed = models.BooleanField(default=False)
    ai_summary = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    stock_deducted = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    receipt_number = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['company', 'number'], name='unique_company_order_number')
        ]
        ordering = ['-created_at']

    @property
    def balance(self):
        return max(Decimal('0'), self.total - self.amount_paid)

    def recalculate(self):
        subtotal = sum((item.line_total for item in self.items.all()), Decimal('0'))
        self.subtotal = subtotal
        self.total = max(Decimal('0'), subtotal - self.discount)
        if self.invoice_id:
            self.invoice.discount = self.discount
            self.invoice.recalculate()
            self.amount_paid = self.invoice.amount_paid
            if self.invoice.status == 'PAID':
                self.status = self.Status.PAID
            elif self.invoice.status == 'PARTIAL':
                self.status = self.Status.PARTIAL
        self.save(update_fields=['subtotal', 'total', 'amount_paid', 'status', 'updated_at'])

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=0)

    @property
    def line_total(self):
        return self.quantity * self.unit_price


class PaymentPushRequest(TenantModel):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'En attente du client'
        APPROVED = 'APPROVED', 'Approuvée'
        DECLINED = 'DECLINED', 'Refusée'
        EXPIRED = 'EXPIRED', 'Expirée'
        FAILED = 'FAILED', 'Échec'

    class Provider(models.TextChoices):
        MVOLA = 'MVOLA', 'MVola'
        ORANGE_MONEY = 'ORANGE_MONEY', 'Orange Money'
        AIRTEL_MONEY = 'AIRTEL_MONEY', 'Airtel Money'
        PAPI_LINK = 'PAPI_LINK', 'Lien de paiement Papi'

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='push_requests')
    provider = models.CharField(max_length=30, choices=Provider.choices)
    phone = models.CharField(max_length=40)
    amount = models.DecimalField(max_digits=14, decimal_places=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    external_reference = models.CharField(max_length=120, blank=True)
    notification_token = models.CharField(max_length=255, blank=True)
    payment_link = models.URLField(max_length=1000, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payment_push_requests',
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['company', 'external_reference'],
                condition=~models.Q(external_reference=''),
                name='unique_company_payment_push_reference',
            )
        ]


class CashClosure(TenantModel):
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='cash_closures',
    )
    closure_date = models.DateField()
    theoretical_cash = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    counted_cash = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    difference = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    mobile_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    bank_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    transaction_count = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-closure_date', '-closed_at']
        constraints = [
            models.UniqueConstraint(
                fields=['company', 'cashier', 'closure_date'],
                name='unique_cashier_closure_per_day',
            )
        ]

    def save(self, *args, **kwargs):
        self.difference = self.counted_cash - self.theoretical_cash
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.cashier} - {self.closure_date}'


class Expense(TenantModel):
    category = models.CharField(max_length=100)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=14, decimal_places=0)
    expense_date = models.DateField()
    method = models.CharField(max_length=30, default='CASH')
    reference = models.CharField(max_length=100, blank=True)

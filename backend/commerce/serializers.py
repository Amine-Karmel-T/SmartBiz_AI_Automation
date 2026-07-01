from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import (
    CashClosure,
    Expense,
    Invoice,
    InvoiceItem,
    Order,
    OrderItem,
    Payment,
    PaymentPushRequest,
    Product,
    Quotation,
    QuotationItem,
    StockMovement,
)


class ProductSerializer(serializers.ModelSerializer):
    low_stock = serializers.SerializerMethodField()
    available_stock = serializers.DecimalField(
        source='stock', max_digits=14, decimal_places=2, read_only=True
    )
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Product
        exclude = ('company',)

    def get_low_stock(self, obj) -> bool:
        return obj.product_type == 'PRODUCT' and obj.stock <= obj.low_stock_threshold

    def get_image_url(self, obj) -> str:
        return f'/product-images/{obj.image_key or "generic"}.svg'


class StockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = StockMovement
        exclude = ('company', 'applied')


class QuotationItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)

    class Meta:
        model = QuotationItem
        fields = '__all__'
        read_only_fields = ('quotation',)


class QuotationSerializer(serializers.ModelSerializer):
    items = QuotationItemSerializer(many=True, required=False)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)
    currency = serializers.SerializerMethodField()

    class Meta:
        model = Quotation
        exclude = ('company',)

    def get_currency(self, obj) -> str:
        return obj.company.currency

    def create(self, validated_data):
        items = validated_data.pop('items', [])
        quotation = Quotation.objects.create(**validated_data)
        for item in items:
            QuotationItem.objects.create(quotation=quotation, **item)
        quotation.recalculate()
        return quotation

    def update(self, instance, validated_data):
        items = validated_data.pop('items', None)
        instance = super().update(instance, validated_data)
        if items is not None:
            instance.items.all().delete()
            for item in items:
                QuotationItem.objects.create(quotation=instance, **item)
        instance.recalculate()
        return instance


class InvoiceItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)

    class Meta:
        model = InvoiceItem
        fields = '__all__'
        read_only_fields = ('invoice',)


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, required=False)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)
    balance = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)
    currency = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        exclude = ('company',)

    def get_currency(self, obj) -> str:
        return obj.company.currency

    def create(self, validated_data):
        items = validated_data.pop('items', [])
        invoice = Invoice.objects.create(**validated_data)
        for item in items:
            InvoiceItem.objects.create(invoice=invoice, **item)
        invoice.recalculate()
        return invoice

    def update(self, instance, validated_data):
        items = validated_data.pop('items', None)
        instance = super().update(instance, validated_data)
        if items is not None:
            instance.items.all().delete()
            for item in items:
                InvoiceItem.objects.create(invoice=instance, **item)
        instance.recalculate()
        return instance


class PaymentSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)

    class Meta:
        model = Payment
        exclude = ('company',)

    def validate(self, attrs):
        invoice = attrs['invoice']
        user = self.context['request'].user
        if invoice.company_id != user.company_id:
            raise serializers.ValidationError('Facture inaccessible.')
        if attrs['amount'] <= 0:
            raise serializers.ValidationError('Le montant doit être positif.')
        if attrs['amount'] > invoice.balance:
            raise serializers.ValidationError('Le paiement dépasse le solde.')
        return attrs


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_sku = serializers.CharField(source='product.sku', read_only=True)
    product_image = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product',
            'product_name',
            'product_sku',
            'product_image',
            'description',
            'quantity',
            'unit_price',
            'line_total',
        )

    def get_product_image(self, obj):
        return f'/product-images/{obj.product.image_key or "generic"}.svg'


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    agent_name = serializers.SerializerMethodField()
    cashier_name = serializers.SerializerMethodField()
    balance = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)
    currency = serializers.SerializerMethodField()
    invoice_number = serializers.CharField(source='invoice.number', read_only=True)

    class Meta:
        model = Order
        exclude = ('company', 'stock_deducted')
        read_only_fields = (
            'number',
            'agent',
            'cashier',
            'invoice',
            'source_conversation',
            'status',
            'subtotal',
            'total',
            'amount_paid',
            'paid_at',
            'receipt_number',
            'ai_generated',
            'ai_confirmed',
            'ai_summary',
        )

    def get_agent_name(self, obj):
        return (obj.agent.get_full_name() or obj.agent.username) if obj.agent else '—'

    def get_cashier_name(self, obj):
        return (obj.cashier.get_full_name() or obj.cashier.username) if obj.cashier else '—'

    def get_currency(self, obj):
        return obj.company.currency

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError('Ajoutez au moins un produit à la commande.')
        company = self.context['request'].user.company
        for item in items:
            product = item['product']
            if product.company_id != company.id or not product.is_active:
                raise serializers.ValidationError('Un produit sélectionné est inaccessible.')
            if item['quantity'] <= 0:
                raise serializers.ValidationError('La quantité doit être positive.')
            if product.product_type == 'PRODUCT' and item['quantity'] > product.stock:
                raise serializers.ValidationError(f'Stock insuffisant pour {product.name}.')
        return items

    def create(self, validated_data):
        request = self.context['request']
        items = validated_data.pop('items')
        company = request.user.company
        with transaction.atomic():
            sequence = Order.objects.filter(company=company).count() + 1
            number = f'CMD-{company.id:02d}-{sequence:06d}'
            while Order.objects.filter(company=company, number=number).exists():
                sequence += 1
                number = f'CMD-{company.id:02d}-{sequence:06d}'
            order = Order.objects.create(
                company=company,
                number=number,
                agent=request.user,
                **validated_data,
            )
            for item in items:
                product = item['product']
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    description=item.get('description') or product.name,
                    quantity=item['quantity'],
                    unit_price=item.get('unit_price') or product.sale_price,
                )
            order.recalculate()
        return order

    def update(self, instance, validated_data):
        if instance.status != Order.Status.DRAFT:
            raise serializers.ValidationError('Cette commande ne peut plus être modifiée.')
        items = validated_data.pop('items', None)
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if items is not None:
                instance.items.all().delete()
                for item in items:
                    product = item['product']
                    OrderItem.objects.create(
                        order=instance,
                        product=product,
                        description=item.get('description') or product.name,
                        quantity=item['quantity'],
                        unit_price=item.get('unit_price') or product.sale_price,
                    )
            instance.recalculate()
        return instance


class CheckoutSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=0)
    method = serializers.ChoiceField(choices=Payment._meta.get_field('method').choices)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def validate_amount(self, value):
        if value <= Decimal('0'):
            raise serializers.ValidationError('Le montant doit être supérieur à zéro.')
        return value


class InitiatePushSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=0)
    provider = serializers.ChoiceField(choices=PaymentPushRequest.Provider.choices)
    phone = serializers.CharField(max_length=40)

    def validate_phone(self, value):
        compact = ''.join(char for char in value if char.isdigit() or char == '+')
        if len(''.join(char for char in compact if char.isdigit())) < 9:
            raise serializers.ValidationError('Numéro de téléphone incomplet.')
        return compact

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('Le montant doit être supérieur à zéro.')
        return value


class PaymentPushRequestSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source='order.number', read_only=True)
    provider_label = serializers.CharField(source='get_provider_display', read_only=True)

    class Meta:
        model = PaymentPushRequest
        exclude = ('company', 'provider_payload', 'notification_token')
        read_only_fields = (
            'order',
            'status',
            'external_reference',
            'requested_by',
            'confirmed_at',
        )


class CashClosureSerializer(serializers.ModelSerializer):
    cashier_name = serializers.SerializerMethodField()

    class Meta:
        model = CashClosure
        exclude = ('company',)
        read_only_fields = (
            'cashier',
            'closure_date',
            'theoretical_cash',
            'difference',
            'mobile_total',
            'bank_total',
            'transaction_count',
            'closed_at',
        )

    def get_cashier_name(self, obj):
        return obj.cashier.get_full_name() or obj.cashier.username


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        exclude = ('company',)

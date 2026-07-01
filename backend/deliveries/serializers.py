from rest_framework import serializers

from accounts.models import User
from commerce.serializers import OrderSerializer

from .models import CashRemittance, Delivery, DeliveryEvent


class DeliveryEventSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryEvent
        exclude = ('company',)

    def get_created_by_name(self, obj):
        return (obj.created_by.get_full_name() or obj.created_by.username) if obj.created_by else 'Système'


class CashRemittanceSerializer(serializers.ModelSerializer):
    courier_name = serializers.SerializerMethodField()
    cashier_name = serializers.SerializerMethodField()

    class Meta:
        model = CashRemittance
        exclude = ('company',)

    def get_courier_name(self, obj):
        return obj.courier.get_full_name() or obj.courier.username

    def get_cashier_name(self, obj):
        return (obj.cashier.get_full_name() or obj.cashier.username) if obj.cashier else '—'


class DeliverySerializer(serializers.ModelSerializer):
    order_data = OrderSerializer(source='order', read_only=True)
    courier_name = serializers.SerializerMethodField()
    courier_avatar = serializers.SerializerMethodField()
    events = DeliveryEventSerializer(many=True, read_only=True)
    remittance = serializers.SerializerMethodField()
    balance_to_collect = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)
    navigation_url = serializers.SerializerMethodField()

    class Meta:
        model = Delivery
        exclude = ('company', 'confirmation_code')
        read_only_fields = (
            'status',
            'collection_status',
            'collected_amount',
            'assigned_at',
            'picked_up_at',
            'out_for_delivery_at',
            'delivered_at',
            'confirmation_expires_at',
        )

    def get_courier_name(self, obj):
        return (obj.assigned_to.get_full_name() or obj.assigned_to.username) if obj.assigned_to else 'Non affecté'

    def get_courier_avatar(self, obj):
        if not obj.assigned_to:
            return '/avatars/delivery.svg'
        if obj.assigned_to.avatar:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.assigned_to.avatar.url) if request else obj.assigned_to.avatar.url
        return '/avatars/delivery.svg'

    def get_remittance(self, obj):
        try:
            return CashRemittanceSerializer(obj.cash_remittance).data
        except CashRemittance.DoesNotExist:
            return None

    def get_navigation_url(self, obj):
        if obj.latitude is not None and obj.longitude is not None:
            return f'https://www.google.com/maps/dir/?api=1&destination={obj.latitude},{obj.longitude}'
        query = ', '.join(part for part in [obj.address, obj.city] if part)
        return f'https://www.google.com/maps/search/?api=1&query={query}' if query else ''

    def validate_assigned_to(self, value):
        if value and value.role != User.Role.DELIVERY:
            raise serializers.ValidationError('L’utilisateur sélectionné n’est pas un livreur.')
        return value


class CreateDeliverySerializer(serializers.Serializer):
    order_id = serializers.IntegerField()
    payment_mode = serializers.ChoiceField(choices=Delivery.PaymentMode.choices)
    recipient_name = serializers.CharField(required=False, allow_blank=True, max_length=180)
    recipient_phone = serializers.CharField(required=False, allow_blank=True, max_length=40)
    address = serializers.CharField()
    city = serializers.CharField(required=False, allow_blank=True, max_length=120)
    landmark = serializers.CharField(required=False, allow_blank=True, max_length=255)
    latitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)
    longitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)
    instructions = serializers.CharField(required=False, allow_blank=True)
    delivery_fee = serializers.DecimalField(required=False, max_digits=14, decimal_places=0, default=0)
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.DELIVERY, is_active=True), required=False, allow_null=True
    )


class ConfirmDeliverySerializer(serializers.Serializer):
    confirmation_code = serializers.CharField(max_length=6)
    collected_amount = serializers.DecimalField(max_digits=14, decimal_places=0, required=False, default=0)
    proof_note = serializers.CharField(required=False, allow_blank=True)
    latitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)
    longitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)


class FailDeliverySerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    latitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)
    longitude = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=7)

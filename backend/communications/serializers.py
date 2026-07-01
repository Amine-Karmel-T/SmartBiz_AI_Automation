from django.conf import settings
from rest_framework import serializers

from .models import ChannelIntegration, Conversation, Message


class ChannelIntegrationSerializer(serializers.ModelSerializer):
    configured = serializers.SerializerMethodField()
    credential_fields = serializers.SerializerMethodField()

    class Meta:
        model = ChannelIntegration
        exclude = ('company',)
        extra_kwargs = {'credentials': {'write_only': True, 'required': False}}
        read_only_fields = ('last_checked_at', 'last_error')

    def get_configured(self, obj):
        from django.conf import settings
        if obj.channel == 'WHATSAPP':
            return bool(
                (obj.credentials or {}).get('access_token') or settings.WHATSAPP_ACCESS_TOKEN
            ) and bool(obj.external_id or settings.WHATSAPP_PHONE_NUMBER_ID)
        return bool(
            (obj.credentials or {}).get('page_access_token') or settings.MESSENGER_PAGE_ACCESS_TOKEN
        ) and bool(obj.external_id or settings.MESSENGER_PAGE_ID)

    def get_credential_fields(self, obj):
        credentials = obj.credentials or {}
        return {
            'access_token_present': bool(credentials.get('access_token') or credentials.get('page_access_token')),
            'external_id_present': bool(obj.external_id),
        }


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        exclude = ('company',)
        read_only_fields = (
            'external_id', 'status', 'sent_at', 'delivered_at', 'read_at',
            'failed_at', 'error_code', 'error_message', 'created_at', 'updated_at',
        )


class ConversationSerializer(serializers.ModelSerializer):
    messages = MessageSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    generated_order_id = serializers.SerializerMethodField()
    generated_order_number = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()
    last_message_status = serializers.SerializerMethodField()
    can_send_demo = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        exclude = ('company',)
        read_only_fields = (
            'last_message_at', 'last_inbound_at', 'last_outbound_at', 'automation_error',
            'created_at', 'updated_at',
        )

    def get_generated_order_id(self, obj):
        try:
            return obj.generated_order.id
        except Exception:
            return None

    def get_generated_order_number(self, obj):
        try:
            return obj.generated_order.number
        except Exception:
            return ''

    def get_unread_count(self, obj):
        annotated = getattr(obj, 'unread_count_value', None)
        if annotated is not None:
            return annotated
        return obj.messages.filter(direction='IN', is_read=False).count()

    def _last_message(self, obj):
        cached = list(getattr(obj, '_prefetched_objects_cache', {}).get('messages', []))
        if cached:
            return cached[-1]
        return obj.messages.order_by('-created_at').first()

    def get_last_message_preview(self, obj):
        message = self._last_message(obj)
        return message.body[:140] if message else ''

    def get_last_message_status(self, obj):
        message = self._last_message(obj)
        return message.status if message else ''

    def get_can_send_demo(self, obj):
        return settings.ENABLE_DEMO_ENDPOINTS and not bool(obj.external_thread_id)


class ConversationListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    unread_count = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()
    last_message_status = serializers.SerializerMethodField()
    can_send_demo = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            'id', 'channel', 'external_thread_id', 'customer', 'customer_name', 'customer_phone',
            'title', 'status', 'mode', 'ai_enabled', 'language', 'last_intent', 'assigned_to',
            'last_message_at', 'last_inbound_at', 'last_outbound_at', 'automation_error',
            'created_at', 'updated_at', 'unread_count', 'last_message_preview', 'last_message_status',
            'can_send_demo',
        )
        read_only_fields = fields

    def get_unread_count(self, obj):
        value = getattr(obj, 'unread_count_value', None)
        return value if value is not None else 0

    def get_last_message_preview(self, obj):
        return (getattr(obj, 'last_message_preview_value', '') or '')[:140]

    def get_last_message_status(self, obj):
        return getattr(obj, 'last_message_status_value', '') or ''

    def get_can_send_demo(self, obj):
        return settings.ENABLE_DEMO_ENDPOINTS and not bool(obj.external_thread_id)

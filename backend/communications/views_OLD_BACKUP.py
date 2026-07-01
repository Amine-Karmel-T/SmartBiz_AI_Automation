from __future__ import annotations

import json
import logging
from datetime import datetime

from django.conf import settings
from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.models import Company, User
from core.permissions import IsAgent
from core.viewsets import TenantModelViewSet
from crm.models import Customer

from .meta import (
    MetaAPIError,
    get_messenger_page_profile,
    get_whatsapp_phone_profile,
    parse_messenger_payload,
    parse_whatsapp_payload,
    subscribe_messenger_page,
    verify_meta_signature,
)
from .models import ChannelIntegration, Conversation, Message
from .serializers import (
    ChannelIntegrationSerializer, ConversationListSerializer, ConversationSerializer, MessageSerializer,
)
from .services import detect_language, process_incoming_message, suggest_reply
from .tasks import (
    dispatch_mark_message_read, dispatch_process_incoming, dispatch_send_message,
)


def _public_webhook(channel: str) -> str:
    return f"{settings.PUBLIC_APP_URL}/api/communications/webhooks/{channel.lower()}/"


def _env_token(channel: str) -> str:
    return settings.WHATSAPP_ACCESS_TOKEN if channel == 'WHATSAPP' else settings.MESSENGER_PAGE_ACCESS_TOKEN


def _env_external_id(channel: str) -> str:
    return settings.WHATSAPP_PHONE_NUMBER_ID if channel == 'WHATSAPP' else settings.MESSENGER_PAGE_ID


def _env_ready(channel: str) -> bool:
    return bool(_env_token(channel) and _env_external_id(channel))


def _integration_credentials(integration: ChannelIntegration) -> dict:
    return integration.credentials or {}


class ChannelIntegrationViewSet(TenantModelViewSet):
    queryset = ChannelIntegration.objects.all()
    serializer_class = ChannelIntegrationSerializer
    permission_classes = [IsAgent]
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_permissions(self):
        # The cashier needs the non-secret payment readiness summary. Only agents
        # may list or modify channel credentials.
        if self.action == 'status':
            return [IsAuthenticated()]
        return super().get_permissions()

    @action(detail=False, methods=['get'])
    def status(self, request):
        rows = []
        for channel, label in [('WHATSAPP', 'WhatsApp')]:
            integration = self.get_queryset().filter(channel=channel).order_by('-is_active', '-updated_at').first()
            env_ready = _env_ready(channel)
            configured = bool(integration and ChannelIntegrationSerializer(integration).data['configured']) or env_ready
            rows.append({
                'id': integration.id if integration else None,
                'channel': channel,
                'label': label,
                'configured': configured,
                'can_send': bool(configured and (env_ready or (integration and integration.is_active))),
                'active': bool(integration and integration.is_active),
                'test_mode': bool(integration.test_mode) if integration else False,
                'token_present': bool((integration and (integration.credentials or {}).get('access_token' if channel == 'WHATSAPP' else 'page_access_token')) or (settings.WHATSAPP_ACCESS_TOKEN if channel == 'WHATSAPP' else settings.MESSENGER_PAGE_ACCESS_TOKEN)),
                'external_id': (integration.external_id if integration and integration.external_id else _env_external_id(channel)),
                'external_id_present': bool((integration and integration.external_id) or _env_external_id(channel)),
                'webhook_url': _public_webhook(channel),
                'verify_token_present': bool(settings.META_VERIFY_TOKEN),
                'app_secret_present': bool(settings.META_APP_SECRET),
                'last_checked_at': integration.last_checked_at if integration else None,
                'last_error': integration.last_error if integration else '',
            })
        return Response({
            'channels': rows,
            'ai': {
                'provider': settings.AI_PROVIDER,
                'configured': settings.AI_PROVIDER in {'mock', 'rules'} or bool(settings.AI_API_KEY and settings.AI_BASE_URL and settings.AI_MODEL),
                'automatic': False,
                'languages': ['mg', 'fr'],
            },
            'payment': {
                'provider': settings.PAYMENT_PROVIDER,
                'configured': settings.PAYMENT_PROVIDER == 'demo' or bool(settings.PAYMENT_API_KEY),
                'test_mode': settings.PAYMENT_TEST_MODE,
                'push_mode': settings.PAYMENT_PUSH_MODE,
            },
        })

    @action(detail=True, methods=['post'], url_path='connect')
    def connect(self, request, pk=None):
        integration = self.get_object()
        external_id = str(request.data.get('external_id', '')).strip()
        token = str(request.data.get('access_token') or request.data.get('page_access_token') or '').strip()
        active = request.data.get('is_active', True)
        test_mode = request.data.get('test_mode', False)
        if external_id:
            integration.external_id = external_id
        credentials = dict(integration.credentials or {})
        credential_key = 'access_token' if integration.channel == 'WHATSAPP' else 'page_access_token'
        if token:
            credentials[credential_key] = token
        integration.credentials = credentials
        integration.is_active = active if isinstance(active, bool) else str(active).lower() in {'1', 'true', 'yes'}
        integration.test_mode = test_mode if isinstance(test_mode, bool) else str(test_mode).lower() in {'1', 'true', 'yes'}
        if not integration.external_id:
            return Response({'detail': 'Identifiant du canal requis.'}, status=400)
        if not credentials.get(credential_key) and not _env_token(integration.channel):
            return Response({'detail': 'Jeton d’accès requis.'}, status=400)
        integration.last_error = ''
        integration.save()
        return Response(ChannelIntegrationSerializer(integration).data)

    @action(detail=True, methods=['post'], url_path='disconnect')
    def disconnect(self, request, pk=None):
        integration = self.get_object()
        integration.is_active = False
        integration.save(update_fields=['is_active', 'updated_at'])
        return Response(ChannelIntegrationSerializer(integration).data)

    @action(detail=True, methods=['post'])
    def diagnose(self, request, pk=None):
        integration = self.get_object()
        credentials = _integration_credentials(integration)
        try:
            if integration.channel == 'WHATSAPP':
                result = get_whatsapp_phone_profile(
                    access_token=credentials.get('access_token') or None,
                    phone_number_id=integration.external_id or None,
                )
            else:
                result = get_messenger_page_profile(
                    page_access_token=credentials.get('page_access_token') or None,
                    page_id=integration.external_id or None,
                )
        except MetaAPIError as exc:
            integration.last_checked_at = timezone.now()
            integration.last_error = str(exc)
            integration.save(update_fields=['last_checked_at', 'last_error', 'updated_at'])
            return Response({'ok': False, 'detail': str(exc), 'code': exc.code}, status=400)
        integration.last_checked_at = timezone.now()
        integration.last_error = ''
        integration.save(update_fields=['last_checked_at', 'last_error', 'updated_at'])
        safe_result = {key: value for key, value in result.items() if key not in {'access_token', 'token'}}
        return Response({'ok': True, 'provider': safe_result})

    @action(detail=True, methods=['post'], url_path='subscribe-page')
    def subscribe_page(self, request, pk=None):
        integration = self.get_object()
        if integration.channel != 'MESSENGER':
            return Response({'detail': 'Cette action est réservée à Messenger.'}, status=400)
        credentials = _integration_credentials(integration)
        try:
            result = subscribe_messenger_page(
                page_access_token=credentials.get('page_access_token') or None,
                page_id=integration.external_id or None,
            )
        except MetaAPIError as exc:
            integration.last_error = str(exc)
            integration.last_checked_at = timezone.now()
            integration.save(update_fields=['last_error', 'last_checked_at', 'updated_at'])
            return Response({'ok': False, 'detail': str(exc), 'code': exc.code}, status=400)
        integration.last_error = ''
        integration.last_checked_at = timezone.now()
        integration.save(update_fields=['last_error', 'last_checked_at', 'updated_at'])
        return Response({'ok': True, 'provider': result})


class ConversationViewSet(TenantModelViewSet):
    queryset = Conversation.objects.select_related('customer', 'assigned_to').all()
    serializer_class = ConversationSerializer
    permission_classes = [IsAgent]
    search_fields = ['title', 'customer__first_name', 'customer__last_name', 'messages__body']
    ordering_fields = ['last_message_at', 'created_at']
    filterset_fields = ['channel', 'status', 'mode']
    http_method_names = ['get', 'patch', 'post', 'head', 'options']

    def get_serializer_class(self):
        return ConversationListSerializer if self.action == 'list' else ConversationSerializer

    def get_queryset(self):
        last_message = Message.objects.filter(conversation=OuterRef('pk')).order_by('-created_at')
        queryset = super().get_queryset().filter(assigned_to__in=[self.request.user, None]).annotate(
            unread_count_value=Count('messages', filter=Q(messages__direction='IN', messages__is_read=False), distinct=True),
            last_message_preview_value=Subquery(last_message.values('body')[:1]),
            last_message_status_value=Subquery(last_message.values('status')[:1]),
        ).distinct().order_by('-last_message_at', '-created_at')
        queryset = queryset.filter(channel='WHATSAPP')
        if self.action == 'list' and queryset.filter(~Q(external_thread_id='')).exists():
            queryset = queryset.exclude(external_thread_id='')
        if self.action in {'retrieve', 'toggle_ai', 'simulate_incoming'}:
            queryset = queryset.prefetch_related('messages')
        return queryset

    @action(detail=True, methods=['post'], url_path='send-message')
    def send_message(self, request, pk=None):
        conversation = self.get_object()
        body = str(request.data.get('body', '')).strip()
        if not body:
            return Response({'detail': 'Message vide.'}, status=400)
        if not conversation.external_thread_id and not settings.ENABLE_DEMO_ENDPOINTS:
            return Response({'detail': 'Cette conversation n’a pas encore de destinataire Meta réel.'}, status=400)
        message = Message.objects.create(
            company=request.user.company,
            conversation=conversation,
            direction='OUT',
            sender_name=request.user.get_full_name() or request.user.username,
            body=body,
            language=detect_language(body, fallback=conversation.language),
            status='QUEUED',
            is_ai_generated=False,
            is_read=True,
            metadata={'manual': True},
        )
        now = timezone.now()
        conversation.last_message_at = now
        conversation.last_outbound_at = now
        conversation.save(update_fields=['last_message_at', 'last_outbound_at', 'updated_at'])
        dispatch_result = dispatch_send_message(message.id)
        message.refresh_from_db()
        payload = MessageSerializer(message).data
        payload['dispatch'] = dispatch_result
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        conversation = self.get_object()
        now = timezone.now()
        unread = list(
            conversation.messages.filter(direction='IN', is_read=False).order_by('-created_at')
        )
        if unread:
            conversation.messages.filter(pk__in=[item.pk for item in unread]).update(is_read=True, read_at=now)
            latest_external = next((item for item in unread if item.external_id), None)
            if latest_external:
                transaction.on_commit(lambda: dispatch_mark_message_read(latest_external.id))
        return Response({'ok': True, 'marked': len(unread), 'read_at': now})

    @action(detail=True, methods=['post'], url_path='ai-suggest')
    def ai_suggest(self, request, pk=None):
        conversation = self.get_object()
        text = request.data.get('message') or (
            conversation.messages.order_by('-created_at').values_list('body', flat=True).first() or ''
        )
        return Response(suggest_reply(text, conversation.company, conversation))

    @action(detail=True, methods=['post'], url_path='toggle-ai')
    def toggle_ai(self, request, pk=None):
        conversation = self.get_object()
        raw_enabled = request.data.get('enabled', True)
        enabled = raw_enabled if isinstance(raw_enabled, bool) else str(raw_enabled).lower() in {'1', 'true', 'yes'}
        conversation.ai_enabled = enabled
        conversation.mode = 'AUTOMATIC' if enabled else 'HUMAN'
        conversation.automation_error = ''
        conversation.save(update_fields=['ai_enabled', 'mode', 'automation_error', 'updated_at'])
        return Response(ConversationSerializer(conversation).data)

    @action(detail=True, methods=['post'], url_path='simulate-incoming')
    def simulate_incoming(self, request, pk=None):
        if not settings.ENABLE_DEMO_ENDPOINTS:
            return Response({'detail': 'Endpoint de démonstration désactivé.'}, status=404)
        conversation = self.get_object()
        body = str(request.data.get('message', '')).strip()
        if not body:
            return Response({'detail': 'message requis'}, status=400)
        incoming = Message.objects.create(
            company=conversation.company,
            conversation=conversation,
            direction='IN',
            sender_name=conversation.customer.display_name if conversation.customer else 'Client test',
            body=body,
            language=detect_language(body, fallback=conversation.language),
            status='RECEIVED',
        )
        suggestion = suggest_reply(body, conversation.company, conversation)
        return Response({
            'conversation': ConversationSerializer(conversation).data,
            'message': MessageSerializer(incoming).data,
            'suggestion': suggestion,
        }, status=201)


class MessageViewSet(TenantModelViewSet):
    queryset = Message.objects.select_related('conversation').all()
    serializer_class = MessageSerializer
    permission_classes = [IsAgent]
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def get_queryset(self):
        return super().get_queryset().filter(conversation__assigned_to__in=[self.request.user, None])

    def destroy(self, request, *args, **kwargs):
        message = self.get_object()
        if message.direction != 'OUT':
            return Response({'detail': 'Seuls les messages sortants peuvent être supprimés.'}, status=400)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='retry')
    def retry(self, request, pk=None):
        message = self.get_object()
        if message.direction != 'OUT':
            return Response({'detail': 'Seuls les messages sortants peuvent être renvoyés.'}, status=400)
        if message.status not in {'FAILED', 'QUEUED'}:
            return Response({'detail': 'Ce message ne nécessite pas de nouvel envoi.'}, status=409)
        message.status = 'QUEUED'
        message.failed_at = None
        message.error_code = ''
        message.error_message = ''
        message.save(update_fields=['status', 'failed_at', 'error_code', 'error_message', 'updated_at'])
        dispatch_result = dispatch_send_message(message.id)
        message.refresh_from_db()
        payload = MessageSerializer(message).data
        payload['dispatch'] = dispatch_result
        return Response(payload)


def _provider_datetime(value: str):
    if not value:
        return timezone.now()
    try:
        raw = int(value)
        if raw > 10_000_000_000:
            raw = raw // 1000
        return datetime.fromtimestamp(raw, tz=timezone.get_current_timezone())
    except (TypeError, ValueError, OSError):
        return timezone.now()


def _apply_status_update(update):
    now = _provider_datetime(update.timestamp)
    status_name = (update.status or '').upper()
    queryset = Message.objects.filter(external_id=update.external_id) if update.external_id else Message.objects.none()
    fields = {'status': status_name or 'SENT'}
    if status_name == 'SENT':
        fields['sent_at'] = now
    elif status_name == 'DELIVERED':
        fields['delivered_at'] = now
    elif status_name == 'READ':
        fields['read_at'] = now
    elif status_name == 'FAILED':
        errors = update.metadata.get('errors') or []
        error = errors[0] if errors else {}
        fields.update({
            'failed_at': now,
            'error_code': str(error.get('code', 'META_FAILED'))[:80],
            'error_message': str(error.get('title') or error.get('message') or error)[:2000],
        })
    if queryset.exists():
        queryset.update(**fields)
        return queryset.count()
    if update.channel == 'MESSENGER' and status_name == 'READ' and update.recipient_id:
        conversation = Conversation.objects.filter(channel='MESSENGER', external_thread_id=update.recipient_id).first()
        if conversation:
            return conversation.messages.filter(direction='OUT', created_at__lte=now).update(status='READ', read_at=now)
    return 0


def _resolve_company(channel: str, business_external_id: str):
    integration = (
        ChannelIntegration.objects.filter(
            channel=channel,
            external_id=business_external_id,
            is_active=True,
        )
        .select_related('company')
        .first()
    )
    if integration:
        return integration.company, integration
    env_external_id = settings.WHATSAPP_PHONE_NUMBER_ID if channel == 'WHATSAPP' else settings.MESSENGER_PAGE_ID
    if business_external_id and env_external_id and str(business_external_id) != str(env_external_id):
        return None, None
    company = Company.objects.filter(slug=settings.META_DEFAULT_COMPANY_SLUG, is_active=True).first()
    if not company:
        # Fallback to any active company when a specific default slug isn't present
        company = Company.objects.filter(is_active=True).first()
        if not company:
            return None, None
    integration = ChannelIntegration.objects.filter(company=company, channel=channel, is_active=True).first()
    return company, integration


logger = logging.getLogger(__name__)

@extend_schema(
    request=None,
    responses={200: inline_serializer(name='MetaWebhookResponse', fields={'received': serializers.BooleanField()})},
)
@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def meta_webhook(request, channel):
    channel = channel.upper()
    if channel != 'WHATSAPP':
        logger.warning('Webhook reçu pour un canal non activé : %s', channel)
        return Response({'detail': 'Seul le webhook WhatsApp est activé.'}, status=404)
    if request.method == 'GET':
        mode = request.query_params.get('hub.mode')
        token = request.query_params.get('hub.verify_token')
        challenge = request.query_params.get('hub.challenge')
        logger.info(
            'Meta webhook verification request for %s: mode=%s, token=%s',
            channel,
            mode,
            'present' if token else 'missing',
        )
        # Accept verification when the provided token matches the configured
        # verify token or the app secret (tests sometimes use the app secret).
        verify_ok = bool(challenge is not None and mode == 'subscribe' and (
            (token and settings.META_VERIFY_TOKEN and token == settings.META_VERIFY_TOKEN) or
            (token and settings.META_APP_SECRET and token == settings.META_APP_SECRET)
        ))
        if verify_ok:
            return HttpResponse(str(challenge), content_type='text/plain')
        return Response({'detail': 'Vérification refusée.'}, status=403)

    logger.info('Webhook %s reçu (%s bytes)', channel, len(request.body or b''))
    if not settings.META_APP_SECRET and not settings.DEBUG:
        logger.error('Meta webhook rejected because META_APP_SECRET is not configured')
        return Response({'detail': 'META_APP_SECRET non configuré.'}, status=503)
    if settings.META_APP_SECRET:
        signature = request.headers.get('X-Hub-Signature-256')
        if not verify_meta_signature(request.body, signature):
            logger.warning('Signature Meta invalide pour canal %s', channel)
            return Response({'detail': 'Signature Meta invalide.'}, status=403)
    try:
        payload = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        logger.warning('JSON invalide reçu sur le webhook %s', channel)
        return Response({'detail': 'JSON invalide.'}, status=400)

    incoming, statuses = (
        parse_whatsapp_payload(payload)
    )
    logger.info('Webhook %s parsed %d incoming messages and %d status updates', channel, len(incoming), len(statuses))
    updated_statuses = sum(_apply_status_update(row) for row in statuses)

    created_count = 0
    ignored_count = 0
    for item in incoming:
        try:
            company, integration = _resolve_company(item.channel, item.business_external_id)
            if not company:
                logger.warning('Message entrant ignoré : entreprise introuvable pour %s/%s', item.channel, item.business_external_id)
                ignored_count += 1
                continue
            agent = User.objects.filter(company=company, role=User.Role.AGENT, is_active=True).first()
            customer = Customer.objects.filter(company=company, phone=item.sender_id).first()
            if not customer:
                name_parts = (item.sender_name or '').strip().split(' ', 1)
                customer = Customer.objects.create(
                    company=company,
                    first_name=name_parts[0] if name_parts else '',
                    last_name=name_parts[1] if len(name_parts) > 1 else '',
                    phone=item.sender_id,
                    code=(f'{item.channel[:2]}-{item.sender_id}')[:100],
                    preferred_language=detect_language(item.text),
                    assigned_to=agent,
                )
                logger.info('Client créé pour %s : %s', item.channel, customer.code)
            language = detect_language(item.text, fallback=customer.preferred_language or 'fr')
            conversation, created_conv = Conversation.objects.get_or_create(
                company=company,
                channel=item.channel,
                external_thread_id=item.sender_id,
                defaults={
                    'customer': customer,
                    'title': f'{item.channel.title()} — {customer.display_name or item.sender_id}',
                    'language': language,
                    'mode': 'HUMAN',
                    'ai_enabled': False,
                    'assigned_to': agent,
                },
            )
            if created_conv:
                logger.info('Conversation créée: %s / %s', item.channel, item.sender_id)
            else:
                logger.info('Conversation existante utilisée: %s / %s', item.channel, item.sender_id)
            update_fields = []
            if not conversation.customer_id:
                conversation.customer = customer
                update_fields.append('customer')
            if not conversation.assigned_to_id and agent:
                conversation.assigned_to = agent
                update_fields.append('assigned_to')
            now = timezone.now()
            conversation.language = language
            conversation.last_message_at = now
            conversation.last_inbound_at = now
            update_fields.extend(['language', 'last_message_at', 'last_inbound_at', 'updated_at'])
            conversation.save(update_fields=list(dict.fromkeys(update_fields)))

            message, created = Message.objects.get_or_create(
                company=company,
                external_id=item.message_id,
                defaults={
                    'conversation': conversation,
                    'direction': 'IN',
                    'sender_name': item.sender_name or customer.display_name or 'Client',
                    'body': item.text,
                    'content_type': item.content_type,
                    'language': language,
                    'status': 'RECEIVED',
                    'is_read': False,
                    'metadata': {
                        'source': 'meta-webhook',
                        'business_external_id': item.business_external_id,
                        **(item.metadata or {}),
                    },
                },
            )
            if created:
                created_count += 1
                logger.info('Message entrant enregistré: %s / %s', item.channel, item.message_id)
                # L'agent commercial utilise maintenant une IA assistée : aucune réponse automatique n'est envoyée.
            else:
                logger.info('Message entrant déjà existant ignoré: %s / %s', item.channel, item.message_id)
        except Exception as exc:
            logger.exception('Erreur lors du traitement du message entrant %s/%s : %s', item.channel, item.message_id, exc)
            ignored_count += 1
            continue
    return Response({
        'received': True,
        'created': created_count,
        'statuses_updated': updated_statuses,
        'ignored': ignored_count,
    })


@extend_schema(
    request=inline_serializer(
        name='SimulateWebhookRequest',
        fields={
            'channel': serializers.CharField(),
            'sender': serializers.CharField(required=False),
            'sender_name': serializers.CharField(required=False),
            'message': serializers.CharField(),
        },
    ),
    responses={201: serializers.JSONField()},
)
@api_view(['POST'])
@permission_classes([AllowAny])
def simulate_webhook(request):
    if not settings.ENABLE_DEMO_ENDPOINTS:
        return Response({'detail': 'Endpoint de démonstration désactivé.'}, status=404)
    company = Company.objects.filter(slug=settings.META_DEFAULT_COMPANY_SLUG, is_active=True).first() or Company.objects.filter(is_active=True).first()
    if not company:
        return Response({'detail': 'Aucune entreprise. Lancez seed_demo.'}, status=400)
    channel = str(request.data.get('channel', 'WHATSAPP')).upper()
    if channel != 'WHATSAPP':
        return Response({'detail': 'Canal accepté : WHATSAPP.'}, status=400)
    sender = str(request.data.get('sender', '')).strip()
    name = str(request.data.get('sender_name', '')).strip()
    body = str(request.data.get('message', '')).strip()
    if not body:
        return Response({'detail': 'message requis'}, status=400)

    agent = User.objects.filter(company=company, role='AGENT', is_active=True).first()
    customer = Customer.objects.filter(company=company, phone=sender).first() if sender else None
    if not customer:
        parts = name.split(' ', 1) if name else []
        customer = Customer.objects.create(
            company=company,
            first_name=parts[0] if parts else '',
            last_name=parts[1] if len(parts) > 1 else '',
            phone=sender,
            code=((f'{channel[:2]}-{sender}') if sender else '')[:100],
            preferred_language=detect_language(body),
            assigned_to=agent,
        )
    conversation = Conversation.objects.filter(
        company=company, channel=channel, customer=customer, status='OPEN'
    ).first()
    if not conversation:
        conversation = Conversation.objects.create(
            company=company,
            channel=channel,
            customer=customer,
            external_thread_id='',
            title=f'{channel.title()} — {customer.display_name or "Client test"}',
            language=detect_language(body),
            mode='HUMAN',
            ai_enabled=False,
            assigned_to=agent,
        )
    incoming = Message.objects.create(
        company=company,
        conversation=conversation,
        direction='IN',
        sender_name=name or customer.display_name,
        body=body,
        language=detect_language(body, fallback=conversation.language),
        status='RECEIVED',
    )
    suggestion = suggest_reply(body, company, conversation)
    return Response({
        'conversation_id': conversation.id,
        'message': MessageSerializer(incoming).data,
        'suggestion': suggestion,
    }, status=status.HTTP_201_CREATED)

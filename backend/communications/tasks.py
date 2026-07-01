from __future__ import annotations

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .meta import (
    MetaAPIError,
    mark_whatsapp_message_read,
    send_messenger_sender_action,
    send_messenger_text,
    send_whatsapp_text,
)
from .models import ChannelIntegration, Message
from .services import process_incoming_message


def _integration_for(conversation):
    return (
        ChannelIntegration.objects.filter(
            company=conversation.company,
            channel=conversation.channel,
            is_active=True,
        )
        .order_by('-updated_at')
        .first()
    )


def _credentials(integration):
    credentials = integration.credentials if integration else {}
    return credentials or {}


def _failure_fields(exc: Exception) -> dict:
    now = timezone.now()
    code = getattr(exc, 'code', '') or exc.__class__.__name__
    return {
        'status': 'FAILED',
        'failed_at': now,
        'error_code': str(code)[:80],
        'error_message': str(exc)[:2000],
    }


def send_outgoing_message(message: Message):
    """Send one queued message through the configured Meta channel.

    The database state is updated only after the provider answers. Re-running this
    function is idempotent once an external provider id has been recorded.
    """
    message = Message.objects.select_related('conversation', 'conversation__company').get(pk=message.pk)
    conversation = message.conversation
    if message.direction != 'OUT':
        return {'skipped': True, 'reason': 'not-outgoing'}
    if message.external_id and message.status in {'SENT', 'DELIVERED', 'READ'}:
        return {'duplicate': True, 'external_id': message.external_id}
    if not conversation.external_thread_id:
        message.status = 'SIMULATED'
        message.sent_at = timezone.now()
        message.error_code = ''
        message.error_message = ''
        message.save(update_fields=['status', 'sent_at', 'error_code', 'error_message', 'updated_at'])
        return {'simulated': True, 'reason': 'no-external-recipient'}

    integration = _integration_for(conversation)
    if integration and integration.test_mode:
        message.status = 'SIMULATED'
        message.sent_at = timezone.now()
        message.save(update_fields=['status', 'sent_at', 'updated_at'])
        return {'simulated': True, 'reason': 'integration-test-mode'}

    credentials = _credentials(integration)
    try:
        if conversation.channel == 'WHATSAPP':
            result = send_whatsapp_text(
                recipient=conversation.external_thread_id,
                text=message.body,
                access_token=credentials.get('access_token') or None,
                phone_number_id=(integration.external_id if integration else None),
                reply_to_message_id=message.metadata.get('reply_to_external_id') or None,
            )
            external_id = ((result.get('messages') or [{}])[0]).get('id', '')
        elif conversation.channel == 'MESSENGER':
            result = send_messenger_text(
                recipient=conversation.external_thread_id,
                text=message.body,
                page_access_token=credentials.get('page_access_token') or None,
                page_id=(integration.external_id if integration else None),
            )
            external_id = result.get('message_id', '')
        else:
            raise MetaAPIError('Canal de messagerie inconnu.', code='INVALID_CHANNEL')
    except Exception as exc:
        fields = _failure_fields(exc)
        for key, value in fields.items():
            setattr(message, key, value)
        message.save(update_fields=[*fields.keys(), 'updated_at'])
        conversation.automation_error = str(exc)[:2000]
        conversation.save(update_fields=['automation_error', 'updated_at'])
        raise

    now = timezone.now()
    message.external_id = external_id or message.external_id
    message.status = 'SENT'
    message.sent_at = now
    message.failed_at = None
    message.error_code = ''
    message.error_message = ''
    message.metadata = {**message.metadata, 'provider_response': result}
    message.save(
        update_fields=[
            'external_id', 'status', 'sent_at', 'failed_at', 'error_code',
            'error_message', 'metadata', 'updated_at',
        ]
    )
    conversation.last_message_at = now
    conversation.last_outbound_at = now
    conversation.automation_error = ''
    conversation.save(
        update_fields=['last_message_at', 'last_outbound_at', 'automation_error', 'updated_at']
    )
    return result


def _should_retry(exc: Exception) -> bool:
    code = str(getattr(exc, 'code', '') or '')
    return code in {'NETWORK', '1', '2', '4', '17', '32', '613'} or code.startswith('5')


@shared_task(bind=True, max_retries=4)
def process_meta_message(self, message_id: int):
    with transaction.atomic():
        incoming = (
            Message.objects.select_for_update()
            .select_related('conversation', 'conversation__company')
            .get(pk=message_id)
        )
        conversation = incoming.conversation
        metadata = dict(incoming.metadata or {})
        if metadata.get('processed'):
            return {'duplicate': True}
        if not conversation.ai_enabled or conversation.mode == 'HUMAN':
            incoming.metadata = {**metadata, 'processed': True, 'processing': False, 'human_mode': True}
            incoming.save(update_fields=['metadata', 'updated_at'])
            return {'human_mode': True}

        reply = (
            Message.objects.filter(
                company=incoming.company,
                conversation=conversation,
                direction='OUT',
                metadata__incoming_message_id=incoming.id,
            )
            .order_by('-created_at')
            .first()
        )
        if not reply:
            if metadata.get('processing'):
                return {'processing': True}
            incoming.metadata = {**metadata, 'processing': True}
            incoming.save(update_fields=['metadata', 'updated_at'])

    order = None
    try:
        if not reply:
            result = process_incoming_message(conversation, incoming)
            reply = result['reply_message']
            order = result['order']
        send_outgoing_message(reply)
    except Exception as exc:
        Message.objects.filter(pk=message_id).update(
            metadata={**(incoming.metadata or {}), 'processing': False, 'last_error': str(exc)[:1000]}
        )
        if isinstance(exc, MetaAPIError) and _should_retry(exc):
            raise self.retry(exc=exc, countdown=min(60, 2 ** self.request.retries))
        return {'failed': True, 'error': str(exc)}

    with transaction.atomic():
        incoming = Message.objects.select_for_update().get(pk=message_id)
        incoming.metadata = {
            **(incoming.metadata or {}),
            'processed': True,
            'processing': False,
        }
        incoming.save(update_fields=['metadata', 'updated_at'])
    return {'order_id': order.id if order else reply.metadata.get('order_id')}


@shared_task(bind=True, max_retries=4)
def send_message_task(self, message_id: int):
    message = Message.objects.select_related('conversation').get(pk=message_id)
    try:
        return send_outgoing_message(message)
    except MetaAPIError as exc:
        if _should_retry(exc):
            raise self.retry(exc=exc, countdown=min(60, 2 ** self.request.retries))
        return {'failed': True, 'error': str(exc)}


@shared_task(bind=True, max_retries=3)
def mark_message_read_task(self, message_id: int):
    message = Message.objects.select_related('conversation', 'conversation__company').get(pk=message_id)
    if message.direction != 'IN' or not message.external_id:
        return {'skipped': True}
    conversation = message.conversation
    integration = _integration_for(conversation)
    if integration and integration.test_mode:
        return {'simulated': True}
    credentials = _credentials(integration)
    try:
        if conversation.channel == 'WHATSAPP':
            return mark_whatsapp_message_read(
                message_id=message.external_id,
                access_token=credentials.get('access_token') or None,
                phone_number_id=(integration.external_id if integration else None),
            )
        if conversation.channel == 'MESSENGER':
            return send_messenger_sender_action(
                recipient=conversation.external_thread_id,
                action='mark_seen',
                page_access_token=credentials.get('page_access_token') or None,
                page_id=(integration.external_id if integration else None),
            )
        return {'skipped': True}
    except MetaAPIError as exc:
        if _should_retry(exc):
            raise self.retry(exc=exc, countdown=min(30, 2 ** self.request.retries))
        return {'failed': True, 'error': str(exc)}


def dispatch_send_message(message_id: int) -> dict:
    """Queue a message and transparently fall back to synchronous delivery.

    This keeps the send button functional when the worker or Redis is temporarily
    unavailable, while preserving asynchronous delivery in the normal Docker setup.
    """
    try:
        result = send_message_task.apply_async(args=[message_id], retry=False)
        return {'mode': 'queued', 'task_id': result.id}
    except Exception as exc:  # Broker/client exceptions vary by transport.
        message = Message.objects.select_related('conversation').get(pk=message_id)
        provider = send_outgoing_message(message)
        return {'mode': 'synchronous-fallback', 'broker_error': str(exc)[:500], 'provider': provider}


def dispatch_process_incoming(message_id: int) -> dict:
    """Queue automatic AI processing, with a synchronous broker-outage fallback."""
    try:
        result = process_meta_message.apply_async(args=[message_id], retry=False)
        return {'mode': 'queued', 'task_id': result.id}
    except Exception as exc:
        # Run the same task body locally. Calling .run avoids trying the broker again.
        result = process_meta_message.run(message_id)
        return {'mode': 'synchronous-fallback', 'broker_error': str(exc)[:500], 'result': result}


def dispatch_mark_message_read(message_id: int) -> dict:
    """Best-effort provider read receipt that never blocks the UI."""
    try:
        result = mark_message_read_task.apply_async(args=[message_id], retry=False)
        return {'mode': 'queued', 'task_id': result.id}
    except Exception as exc:
        try:
            result = mark_message_read_task.run(message_id)
            return {'mode': 'synchronous-fallback', 'broker_error': str(exc)[:500], 'result': result}
        except Exception as provider_exc:
            return {
                'mode': 'local-only',
                'broker_error': str(exc)[:500],
                'provider_error': str(provider_exc)[:500],
            }

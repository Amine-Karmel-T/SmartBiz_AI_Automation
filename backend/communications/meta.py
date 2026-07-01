from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Any

import requests
from django.conf import settings


class MetaAPIError(RuntimeError):
    def __init__(self, message: str, *, code: str = '', payload: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = str(code or '')
        self.payload = payload or {}


@dataclass
class IncomingMetaMessage:
    channel: str
    business_external_id: str
    sender_id: str
    message_id: str
    text: str
    sender_name: str = ''
    content_type: str = 'TEXT'
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class MetaStatusUpdate:
    channel: str
    external_id: str = ''
    status: str = ''
    timestamp: str = ''
    recipient_id: str = ''
    metadata: dict[str, Any] = field(default_factory=dict)


def _graph_url(path: str) -> str:
    return f"{settings.META_GRAPH_BASE_URL}/{settings.META_GRAPH_VERSION}/{path.lstrip('/')}"


def _json_or_text(response: requests.Response) -> dict[str, Any]:
    try:
        data = response.json()
        return data if isinstance(data, dict) else {'data': data}
    except ValueError:
        return {'raw': response.text[:800]}


def _raise_meta_error(response: requests.Response, label: str) -> None:
    data = _json_or_text(response)
    error = data.get('error') if isinstance(data.get('error'), dict) else {}
    message = error.get('message') or data.get('message') or str(data)
    code = error.get('code') or response.status_code
    raise MetaAPIError(f'{label} HTTP {response.status_code}: {message}', code=str(code), payload=data)


def verify_meta_signature(raw_body: bytes, header: str | None) -> bool:
    if not settings.META_APP_SECRET or not header or not header.startswith('sha256='):
        return False
    expected = hmac.new(
        settings.META_APP_SECRET.encode('utf-8'), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, header.split('=', 1)[1])


def send_whatsapp_text(
    *,
    recipient: str,
    text: str,
    access_token: str | None = None,
    phone_number_id: str | None = None,
    reply_to_message_id: str | None = None,
) -> dict[str, Any]:
    token = access_token or settings.WHATSAPP_ACCESS_TOKEN
    phone_id = phone_number_id or settings.WHATSAPP_PHONE_NUMBER_ID
    if not token or not phone_id:
        raise MetaAPIError('WhatsApp Cloud API non configurée.', code='NOT_CONFIGURED')
    payload: dict[str, Any] = {
        'messaging_product': 'whatsapp',
        'recipient_type': 'individual',
        'to': recipient,
        'type': 'text',
        'text': {'preview_url': True, 'body': text[:4096]},
    }
    if reply_to_message_id:
        payload['context'] = {'message_id': reply_to_message_id}
    try:
        response = requests.post(
            _graph_url(f'{phone_id}/messages'),
            headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
            json=payload,
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('WhatsApp Cloud API est momentanément inaccessible.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'WhatsApp')
    return _json_or_text(response)


def mark_whatsapp_message_read(
    *, message_id: str, access_token: str | None = None, phone_number_id: str | None = None
) -> dict[str, Any]:
    token = access_token or settings.WHATSAPP_ACCESS_TOKEN
    phone_id = phone_number_id or settings.WHATSAPP_PHONE_NUMBER_ID
    if not token or not phone_id or not message_id:
        return {'skipped': True}
    try:
        response = requests.post(
            _graph_url(f'{phone_id}/messages'),
            headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
            json={'messaging_product': 'whatsapp', 'status': 'read', 'message_id': message_id},
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Impossible d’envoyer l’accusé de lecture WhatsApp.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'WhatsApp lecture')
    return _json_or_text(response)


def send_messenger_text(
    *,
    recipient: str,
    text: str,
    page_access_token: str | None = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    token = page_access_token or settings.MESSENGER_PAGE_ACCESS_TOKEN
    page = page_id or settings.MESSENGER_PAGE_ID or 'me'
    if not token:
        raise MetaAPIError('Messenger Platform non configurée.', code='NOT_CONFIGURED')
    try:
        response = requests.post(
            _graph_url(f'{page}/messages'),
            params={'access_token': token},
            json={
                'recipient': {'id': recipient},
                'messaging_type': 'RESPONSE',
                'message': {'text': text[:2000]},
            },
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Messenger Platform est momentanément inaccessible.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'Messenger')
    return _json_or_text(response)


def send_messenger_sender_action(
    *, recipient: str, action: str, page_access_token: str | None = None, page_id: str | None = None
) -> dict[str, Any]:
    token = page_access_token or settings.MESSENGER_PAGE_ACCESS_TOKEN
    page = page_id or settings.MESSENGER_PAGE_ID or 'me'
    if not token or not recipient:
        return {'skipped': True}
    try:
        response = requests.post(
            _graph_url(f'{page}/messages'),
            params={'access_token': token},
            json={'recipient': {'id': recipient}, 'sender_action': action},
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Impossible de mettre à jour l’état Messenger.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'Messenger action')
    return _json_or_text(response)


def get_whatsapp_phone_profile(
    *, access_token: str | None = None, phone_number_id: str | None = None
) -> dict[str, Any]:
    token = access_token or settings.WHATSAPP_ACCESS_TOKEN
    phone_id = phone_number_id or settings.WHATSAPP_PHONE_NUMBER_ID
    if not token or not phone_id:
        raise MetaAPIError('WhatsApp Cloud API non configurée.', code='NOT_CONFIGURED')
    try:
        response = requests.get(
            _graph_url(phone_id),
            params={
                'fields': 'id,display_phone_number,verified_name,quality_rating,platform_type',
                'access_token': token,
            },
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Test WhatsApp impossible : réseau indisponible.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'WhatsApp diagnostic')
    return _json_or_text(response)


def get_messenger_page_profile(
    *, page_access_token: str | None = None, page_id: str | None = None
) -> dict[str, Any]:
    token = page_access_token or settings.MESSENGER_PAGE_ACCESS_TOKEN
    page = page_id or settings.MESSENGER_PAGE_ID or 'me'
    if not token:
        raise MetaAPIError('Messenger Platform non configurée.', code='NOT_CONFIGURED')
    try:
        response = requests.get(
            _graph_url(page),
            params={'fields': 'id,name,link', 'access_token': token},
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Test Messenger impossible : réseau indisponible.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'Messenger diagnostic')
    return _json_or_text(response)


def subscribe_messenger_page(
    *, page_access_token: str | None = None, page_id: str | None = None
) -> dict[str, Any]:
    token = page_access_token or settings.MESSENGER_PAGE_ACCESS_TOKEN
    page = page_id or settings.MESSENGER_PAGE_ID
    if not token or not page:
        raise MetaAPIError('Page Messenger non configurée.', code='NOT_CONFIGURED')
    try:
        response = requests.post(
            _graph_url(f'{page}/subscribed_apps'),
            params={
                'subscribed_fields': 'messages,messaging_postbacks,message_deliveries,message_reads',
                'access_token': token,
            },
            timeout=settings.META_HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise MetaAPIError('Abonnement Messenger impossible : réseau indisponible.', code='NETWORK') from exc
    if not response.ok:
        _raise_meta_error(response, 'Messenger abonnement')
    return _json_or_text(response)


def _whatsapp_text(item: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    kind = str(item.get('type') or 'unknown').lower()
    if kind == 'text':
        return str(item.get('text', {}).get('body', '')).strip(), 'TEXT', {}
    if kind == 'button':
        return str(item.get('button', {}).get('text', '')).strip(), 'BUTTON', {'button': item.get('button', {})}
    if kind == 'interactive':
        interactive = item.get('interactive', {})
        reply = interactive.get('button_reply') or interactive.get('list_reply') or {}
        return str(reply.get('title') or reply.get('id') or '').strip(), 'INTERACTIVE', {'interactive': interactive}
    if kind == 'location':
        location = item.get('location', {})
        text = location.get('name') or location.get('address') or 'Localisation partagée'
        return str(text), 'LOCATION', {'location': location}
    if kind == 'contacts':
        contacts = item.get('contacts') or []
        name = ((contacts[0] if contacts else {}).get('name') or {}).get('formatted_name')
        return f'Contact partagé : {name or "sans nom"}', 'CONTACT', {'contacts': contacts}
    if kind in {'image', 'video', 'audio', 'document', 'sticker'}:
        media = item.get(kind, {})
        caption = str(media.get('caption') or '').strip()
        label = {'image': 'Photo', 'video': 'Vidéo', 'audio': 'Message vocal', 'document': 'Document', 'sticker': 'Sticker'}[kind]
        return caption or f'[{label}]', kind.upper(), {'media': media}
    return f'[{kind or "message"}]', kind.upper(), {'raw_type': kind}


def parse_whatsapp_payload(payload: dict[str, Any]) -> tuple[list[IncomingMetaMessage], list[MetaStatusUpdate]]:
    messages: list[IncomingMetaMessage] = []
    statuses: list[MetaStatusUpdate] = []
    for entry in payload.get('entry', []):
        for change in entry.get('changes', []):
            value = change.get('value', {})
            phone_id = str(value.get('metadata', {}).get('phone_number_id', ''))
            names = {
                str(contact.get('wa_id', '')): str(contact.get('profile', {}).get('name', ''))
                for contact in value.get('contacts', [])
            }
            for item in value.get('messages', []):
                sender = str(item.get('from', ''))
                message_id = str(item.get('id', ''))
                text, content_type, metadata = _whatsapp_text(item)
                if sender and text and message_id:
                    messages.append(
                        IncomingMetaMessage(
                            channel='WHATSAPP',
                            business_external_id=phone_id,
                            sender_id=sender,
                            message_id=message_id,
                            text=text,
                            sender_name=names.get(sender, ''),
                            content_type=content_type,
                            metadata={**metadata, 'timestamp': item.get('timestamp'), 'context': item.get('context')},
                        )
                    )
            for row in value.get('statuses', []):
                statuses.append(
                    MetaStatusUpdate(
                        channel='WHATSAPP',
                        external_id=str(row.get('id', '')),
                        status=str(row.get('status', '')).upper(),
                        timestamp=str(row.get('timestamp', '')),
                        recipient_id=str(row.get('recipient_id', '')),
                        metadata={'errors': row.get('errors', []), 'conversation': row.get('conversation', {})},
                    )
                )
    return messages, statuses


def parse_messenger_payload(payload: dict[str, Any]) -> tuple[list[IncomingMetaMessage], list[MetaStatusUpdate]]:
    messages: list[IncomingMetaMessage] = []
    statuses: list[MetaStatusUpdate] = []
    for entry in payload.get('entry', []):
        page_id = str(entry.get('id', ''))
        for event in entry.get('messaging', []):
            sender = str(event.get('sender', {}).get('id', ''))
            message = event.get('message', {})
            if message and not message.get('is_echo'):
                text = str(message.get('text', '')).strip()
                quick_reply = message.get('quick_reply') or {}
                attachments = message.get('attachments') or []
                content_type = 'TEXT'
                if not text and attachments:
                    first = attachments[0]
                    content_type = str(first.get('type', 'ATTACHMENT')).upper()
                    text = f'[{str(first.get("type", "pièce jointe")).title()}]'
                if not text and quick_reply:
                    text = str(quick_reply.get('payload', '')).strip()
                    content_type = 'QUICK_REPLY'
                message_id = str(message.get('mid', ''))
                if sender and text and message_id:
                    messages.append(
                        IncomingMetaMessage(
                            channel='MESSENGER',
                            business_external_id=page_id,
                            sender_id=sender,
                            message_id=message_id,
                            text=text,
                            content_type=content_type,
                            metadata={'quick_reply': quick_reply, 'attachments': attachments, 'timestamp': event.get('timestamp')},
                        )
                    )
            postback = event.get('postback') or {}
            if sender and postback:
                text = str(postback.get('title') or postback.get('payload') or '').strip()
                if text:
                    messages.append(
                        IncomingMetaMessage(
                            channel='MESSENGER',
                            business_external_id=page_id,
                            sender_id=sender,
                            message_id=f"postback:{event.get('timestamp')}:{sender}",
                            text=text,
                            content_type='POSTBACK',
                            metadata={'postback': postback, 'timestamp': event.get('timestamp')},
                        )
                    )
            delivery = event.get('delivery') or {}
            for mid in delivery.get('mids', []) or []:
                statuses.append(MetaStatusUpdate(channel='MESSENGER', external_id=str(mid), status='DELIVERED', timestamp=str(delivery.get('watermark', ''))))
            read = event.get('read') or {}
            if read:
                statuses.append(MetaStatusUpdate(channel='MESSENGER', status='READ', timestamp=str(read.get('watermark', '')), recipient_id=sender, metadata={'watermark': read.get('watermark')}))
    return messages, statuses

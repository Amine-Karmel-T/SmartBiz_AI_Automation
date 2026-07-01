from __future__ import annotations

import logging
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class PaymentProviderError(RuntimeError):
    pass


PAPI_PROVIDER_MAP = {
    'MVOLA': 'MVOLA',
    'ORANGE_MONEY': 'ORANGE_MONEY',
    'AIRTEL_MONEY': 'AIRTEL_MONEY',
    'PAPI_LINK': None,
}


def normalize_mg_phone(value: str) -> str:
    digits = ''.join(char for char in str(value or '') if char.isdigit())
    if digits.startswith('0') and len(digits) == 10:
        return '+261' + digits[1:]
    if digits.startswith('261'):
        return '+' + digits
    return '+' + digits if digits else ''


def create_mobile_payment(*, order, provider: str | None, phone: str, amount, reference: str) -> dict[str, Any]:
    mode = str(getattr(settings, 'PAYMENT_PROVIDER', 'demo')).lower()
    logger.info('[PAPI] create_mobile_payment START: ref=%s, amt=%s, provider=%s, mode=%s', 
                reference, amount, provider, mode)
    
    if int(amount) < 300:
        logger.warning('[PAPI] Amount too low: %s < 300', amount)
        raise PaymentProviderError('Le montant Papi doit être au moins de 300 Ar.')
    
    if mode == 'demo':
        logger.info('[PAPI] DEMO MODE: returning demo payment link')
        return {
            'mode': 'demo',
            'paymentLink': '',
            'notificationToken': f'DEMO-{reference}',
            'paymentReference': reference,
        }
    
    if mode != 'papi':
        logger.error('[PAPI] INVALID MODE: %s (expected "demo" or "papi")', mode)
        raise PaymentProviderError(f'Fournisseur de paiement inconnu: {mode}')
    
    # PRODUCTION MODE (papi)
    if not settings.PAYMENT_API_KEY:
        logger.error('[PAPI] PAYMENT_API_KEY NOT CONFIGURED')
        raise PaymentProviderError('PAYMENT_API_KEY non configurée.')
    
    logger.info('[PAPI] API Key configured (first 4 chars): %s***', settings.PAYMENT_API_KEY[:4])
    
    if provider and provider not in PAPI_PROVIDER_MAP:
        logger.error('[PAPI] UNSUPPORTED PROVIDER: %s (allowed: %s)', provider, list(PAPI_PROVIDER_MAP.keys()))
        raise PaymentProviderError(f'Opérateur Mobile Money non supporté: {provider}')
    
    papi_provider = PAPI_PROVIDER_MAP.get(provider) if provider else None
    client_name = order.customer.display_name if order.customer else 'Client SmartBiz'
    normalized_phone = normalize_mg_phone(phone)
    
    payload: dict[str, Any] = {
        'amount': int(amount),
        'clientName': client_name,
        'reference': reference,
        'description': f'Paiement SmartBiz {order.number}',
        'successUrl': f'{settings.PUBLIC_APP_URL}/payment/success',
        'failureUrl': f'{settings.PUBLIC_APP_URL}/payment/failure',
        'notificationUrl': f'{settings.PUBLIC_APP_URL}/api/commerce/payment-webhooks/papi/',
        'validDuration': 30,
        'payerPhone': normalized_phone,
        'payerEmail': order.customer.email if order.customer and order.customer.email else '',
        'testReason': 'SmartBiz integration test',
        'isTestMode': bool(settings.PAYMENT_TEST_MODE),
    }
    if papi_provider:
        payload['provider'] = papi_provider
    
    # Log détaillé du payload envoyé
    logger.info('[PAPI] PAYLOAD envoyé à PAPI: provider=%s, amount=%s, payerPhone=***%s, reference=%s',
                papi_provider, payload.get('amount'), 
                normalized_phone[-4:] if normalized_phone else 'N/A',
                reference)
    logger.debug('[PAPI] Payload complet: amount=%s, clientName=%s, phone=%s, provider=%s, testMode=%s',
                 payload.get('amount'), payload.get('clientName'), normalized_phone,
                 papi_provider, payload.get('isTestMode'))
    
    api_url = settings.PAYMENT_API_URL
    logger.info('[PAPI] Calling PAPI API: POST %s', api_url)
    
    try:
        response = requests.post(
            api_url,
            headers={'Content-Type': 'application/json', 'Token': settings.PAYMENT_API_KEY},
            json=payload,
            timeout=30,
        )
        logger.info('[PAPI] HTTP Response code: %d', response.status_code)
        
        response_text = response.text[:800]
        logger.debug('[PAPI] Response body: %s', response_text)
        
        try:
            data = response.json()
            logger.debug('[PAPI] JSON parsed successfully')
        except ValueError as json_err:
            logger.error('[PAPI] JSON parse failed: %s', str(json_err))
            raise PaymentProviderError(f'Réponse PAPI invalide (JSON error): {str(json_err)}') from json_err
    
    except requests.Timeout as exc:
        logger.error('[PAPI] TIMEOUT calling PAPI API')
        raise PaymentProviderError('PAPI timeout (30s): service lent ou injoignable.') from exc
    except requests.ConnectionError as exc:
        logger.error('[PAPI] CONNECTION ERROR: %s', str(exc))
        raise PaymentProviderError(f'Erreur réseau PAPI: {str(exc)}') from exc
    except requests.RequestException as exc:
        logger.error('[PAPI] REQUEST ERROR: %s', str(exc))
        raise PaymentProviderError(f'Erreur PAPI: {str(exc)}') from exc
    
    if not response.ok:
        error_msg = 'Unknown error'
        if isinstance(data, dict):
            error_obj = data.get('error')
            if isinstance(error_obj, dict):
                error_msg = error_obj.get('message') or error_obj.get('code') or str(error_obj)
            else:
                error_msg = data.get('message') or str(error_obj or data)
        else:
            error_msg = str(data)
        
        logger.error('[PAPI] API ERROR (%d): %s', response.status_code, error_msg)
        logger.error('[PAPI] Provider envoyé = %s | Erreur PAPI = %s', papi_provider, error_msg)
        
        # Vérifier si c'est une erreur spécifique à Airtel
        if provider == 'AIRTEL_MONEY' and 'provider' in error_msg.lower():
            raise PaymentProviderError('Airtel Money n\'est pas activé ou la valeur provider envoyée n\'est pas acceptée par PAPI.')
        
        raise PaymentProviderError(f'PAPI error ({response.status_code}): {error_msg}')
    
    result = data.get('data') or {}
    logger.info('[PAPI] API SUCCESS: response has %d keys', len(result))
    logger.debug('[PAPI] Response keys: %s', list(result.keys()))
    
    if not result.get('notificationToken'):
        logger.error('[PAPI] MISSING notificationToken in response data')
        raise PaymentProviderError('PAPI n\'a pas retourné de jeton de notification (notificationToken manquant).')
    
    payment_link = result.get('paymentLink', 'N/A')
    logger.info('[PAPI] SUCCESS: payment_link=%s (first 50 chars)', payment_link[:50] if payment_link else 'EMPTY')
    
    return {'mode': 'papi', **result}

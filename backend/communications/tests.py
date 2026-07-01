from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Company, User
from commerce.models import Order, Product
from operations.models import Notification

from .models import Conversation, Message
from .services import detect_language, suggest_reply


class CommunicationTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Demo', slug='comm')
        self.agent = User.objects.create_user(
            'agent-ai', password='x', company=self.company, role='AGENT'
        )
        self.product = Product.objects.create(
            company=self.company,
            sku='LEN-E14',
            name='Lenovo ThinkPad E14',
            sale_price=4200000,
            purchase_price=3500000,
            stock=4,
        )

    def test_language_malagasy(self):
        self.assertEqual(detect_language('Salama, mbola misy ve ilay produit?'), 'mg')

    def test_language_french(self):
        self.assertEqual(detect_language('Bonjour, quel est le prix du produit ?'), 'fr')

    def test_reply_language(self):
        self.assertEqual(suggest_reply('Salama, ohatrinona ny vidiny?')['language'], 'mg')

    def test_simulated_webhook(self):
        response = APIClient().post(
            '/api/communications/webhooks/simulate/',
            {
                'channel': 'WHATSAPP',
                'sender': '+26134',
                'sender_name': 'Test Client',
                'message': 'Salama, mbola misy ve Lenovo ThinkPad E14?',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['suggestion']['language'], 'mg')

    def test_ai_confirmation_remains_assisted_suggestion_only(self):
        client = APIClient()
        first = client.post(
            '/api/communications/webhooks/simulate/',
            {
                'channel': 'WHATSAPP',
                'sender': '+261340000000',
                'sender_name': 'Client test',
                'message': 'Je veux un Lenovo ThinkPad E14',
            },
            format='json',
        )
        self.assertEqual(first.status_code, 201, first.data)
        second = client.post(
            '/api/communications/webhooks/simulate/',
            {
                'channel': 'WHATSAPP',
                'sender': '+261340000000',
                'sender_name': 'Client test',
                'message': 'Je confirme la commande de 1 Lenovo ThinkPad E14',
            },
            format='json',
        )
        self.assertEqual(second.status_code, 201, second.data)
        self.assertIn('suggestion', second.data)
        self.assertIn('Lenovo ThinkPad E14', second.data['suggestion']['reply'])
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Notification.objects.filter(kind='AI_ORDER').exists())

    def test_delete_outgoing_message(self):
        conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            title='Test conversation',
            assigned_to=self.agent,
        )
        message = Message.objects.create(
            company=self.company,
            conversation=conversation,
            direction='OUT',
            sender_name='Agent AI',
            body='Bonjour client',
        )
        client = APIClient()
        client.force_authenticate(self.agent)
        response = client.delete(f'/api/communications/messages/{message.id}/')
        self.assertEqual(response.status_code, 204, response.data)
        self.assertFalse(Message.objects.filter(pk=message.id).exists())

    def test_delete_incoming_message_is_rejected(self):
        conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            title='Test conversation',
            assigned_to=self.agent,
        )
        message = Message.objects.create(
            company=self.company,
            conversation=conversation,
            direction='IN',
            sender_name='Client',
            body='Bonjour',
        )
        client = APIClient()
        client.force_authenticate(self.agent)
        response = client.delete(f'/api/communications/messages/{message.id}/')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertTrue(Message.objects.filter(pk=message.id).exists())


import hashlib
import hmac
import json
from django.test import override_settings
from .models import ChannelIntegration


class MetaWebhookTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Meta Demo', slug='meta-demo')
        self.agent = User.objects.create_user('meta-agent', password='x', company=self.company, role='AGENT')
        Product.objects.create(
            company=self.company, sku='META-P1', name='Routeur Wi-Fi', sale_price=350000, stock=3
        )
        ChannelIntegration.objects.create(
            company=self.company,
            channel='WHATSAPP',
            name='WhatsApp test',
            external_id='PHONE-123',
            is_active=True,
            test_mode=True,
        )

    @override_settings(META_APP_SECRET='secret', CELERY_TASK_ALWAYS_EAGER=True)
    def test_whatsapp_signature_and_idempotence(self):
        payload = {
            'entry': [{'changes': [{'value': {
                'metadata': {'phone_number_id': 'PHONE-123'},
                'contacts': [{'wa_id': '261340001111', 'profile': {'name': 'Client Meta'}}],
                'messages': [{'from': '261340001111', 'id': 'wamid.123', 'type': 'text', 'text': {'body': 'Bonjour, avez-vous le Routeur Wi-Fi ?'}}],
            }}]}]
        }
        raw = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(b'secret', raw, hashlib.sha256).hexdigest()
        client = APIClient()
        first = client.generic(
            'POST', '/api/communications/webhooks/WHATSAPP/', raw,
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data['created'], 1)
        second = client.generic(
            'POST', '/api/communications/webhooks/WHATSAPP/', raw,
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data['created'], 0)
        self.assertEqual(Message.objects.filter(external_id='wamid.123').count(), 1)

    @override_settings(META_APP_SECRET='secret')
    def test_invalid_meta_signature_rejected(self):
        response = APIClient().generic(
            'POST', '/api/communications/webhooks/WHATSAPP/', b'{}',
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256='sha256=bad',
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(META_APP_SECRET='secret', CELERY_TASK_ALWAYS_EAGER=True)
    def test_whatsapp_webhook_lowercase_route_verification(self):
        client = APIClient()
        response = client.get(
            '/api/communications/webhooks/whatsapp/?hub.mode=subscribe&hub.verify_token=secret&hub.challenge=12345'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode(), '12345')

    @override_settings(META_APP_SECRET='secret', META_DEFAULT_COMPANY_SLUG='meta-demo', CELERY_TASK_ALWAYS_EAGER=True)
    def test_messenger_webhook_lowercase_route_is_disabled(self):
        client = APIClient()
        response = client.get(
            '/api/communications/webhooks/messenger/?hub.mode=subscribe&hub.verify_token=secret&hub.challenge=12345'
        )
        self.assertEqual(response.status_code, 404)

from unittest.mock import patch
from django.utils import timezone


class RealtimeMessagingRegressionTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Realtime', slug='realtime')
        self.agent = User.objects.create_user(
            'realtime-agent', password='x', company=self.company, role='AGENT'
        )
        self.conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            external_thread_id='261340099999',
            title='Client réel',
            assigned_to=self.agent,
            language='mg',
        )

    def test_single_word_malagasy_is_detected(self):
        self.assertEqual(detect_language('Salama'), 'mg')

    @patch('communications.views.dispatch_mark_message_read')
    def test_opening_conversation_marks_messages_read(self, dispatch):
        message = Message.objects.create(
            company=self.company,
            conversation=self.conversation,
            direction='IN',
            sender_name='Client',
            body='Salama',
            external_id='wamid.read-me',
            is_read=False,
        )
        client = APIClient()
        client.force_authenticate(self.agent)
        with self.captureOnCommitCallbacks(execute=True):
            response = client.post(
                f'/api/communications/conversations/{self.conversation.id}/mark-read/'
            )
        self.assertEqual(response.status_code, 200, response.data)
        message.refresh_from_db()
        self.assertTrue(message.is_read)
        self.assertIsNotNone(message.read_at)
        dispatch.assert_called_once_with(message.id)

    @override_settings(
        META_APP_SECRET='secret',
        META_DEFAULT_COMPANY_SLUG='realtime',
        WHATSAPP_PHONE_NUMBER_ID='PHONE-ENV',
        CELERY_TASK_ALWAYS_EAGER=True,
    )
    def test_webhook_uses_default_company_in_production_configuration(self):
        payload = {
            'entry': [{'changes': [{'value': {
                'metadata': {'phone_number_id': 'PHONE-ENV'},
                'contacts': [{'wa_id': '261340088888', 'profile': {'name': 'Miora'}}],
                'messages': [{'from': '261340088888', 'id': 'wamid.env', 'type': 'text', 'text': {'body': 'Salama'}}],
            }}]}]
        }
        raw = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(b'secret', raw, hashlib.sha256).hexdigest()
        response = APIClient().generic(
            'POST', '/api/communications/webhooks/WHATSAPP/', raw,
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['created'], 1)
        self.assertTrue(Message.objects.filter(company=self.company, external_id='wamid.env').exists())

    @override_settings(META_APP_SECRET='secret', META_DEFAULT_COMPANY_SLUG='meta-demo', CELERY_TASK_ALWAYS_EAGER=True)
    def test_messenger_webhook_lowercase_post_is_disabled(self):
        payload = {
            'entry': [{'messaging': [{
                'sender': {'id': '12345'},
                'message': {'mid': 'mid.123', 'text': 'Bonjour depuis Messenger'},
                'timestamp': 1670000000000,
            }]}]
        }
        raw = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(b'secret', raw, hashlib.sha256).hexdigest()
        response = APIClient().generic(
            'POST', '/api/communications/webhooks/messenger/', raw,
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(response.status_code, 404, response.data)
        self.assertFalse(Message.objects.filter(external_id='mid.123').exists())

    @override_settings(META_APP_SECRET='secret')
    def test_delivery_status_webhook_updates_timestamps(self):
        outgoing = Message.objects.create(
            company=self.company,
            conversation=self.conversation,
            direction='OUT',
            body='Bonjour',
            external_id='wamid.out',
            status='SENT',
        )
        payload = {'entry': [{'changes': [{'value': {'statuses': [{
            'id': 'wamid.out', 'status': 'delivered', 'timestamp': '1770000000'
        }]}}]}]}
        raw = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(b'secret', raw, hashlib.sha256).hexdigest()
        response = APIClient().generic(
            'POST', '/api/communications/webhooks/WHATSAPP/', raw,
            content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(response.status_code, 200, response.data)
        outgoing.refresh_from_db()
        self.assertEqual(outgoing.status, 'DELIVERED')
        self.assertIsNotNone(outgoing.delivered_at)


from types import SimpleNamespace
from unittest.mock import Mock

from .meta import send_messenger_text, send_whatsapp_text
from .tasks import dispatch_send_message


class MessagingV52RegressionTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='V52', slug='v52')
        self.agent = User.objects.create_user('v52-agent', password='x', company=self.company, role='AGENT')
        self.client = APIClient()
        self.client.force_authenticate(self.agent)
        self.customer = __import__('crm.models', fromlist=['Customer']).Customer.objects.create(
            company=self.company, first_name='Fara', phone='261340001234', assigned_to=self.agent
        )
        self.conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            external_thread_id='261340001234',
            customer=self.customer,
            title='Fara',
            assigned_to=self.agent,
            language='mg',
        )

    def test_language_examples_from_real_conversation(self):
        self.assertEqual(detect_language("Volako met am 5 millions d'ariany met ve ?", fallback='fr'), 'mg')
        self.assertEqual(detect_language('za ividy', fallback='fr'), 'mg')
        self.assertEqual(detect_language("Acer Aspire 5, j'en veux 2 et j'ai 3 000 000 Ar", fallback='mg'), 'fr')

    @patch('communications.views.dispatch_send_message', return_value={'mode': 'queued', 'task_id': 'test'})
    def test_send_message_button_endpoint_creates_outgoing_message(self, dispatch):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f'/api/communications/conversations/{self.conversation.id}/send-message/',
                {'body': 'Manao ahoana, mbola misy ilay Acer ve?'},
                format='json',
            )
        self.assertEqual(response.status_code, 201, response.data)
        message = Message.objects.get(pk=response.data['id'])
        self.assertEqual(message.direction, 'OUT')
        self.assertEqual(message.status, 'QUEUED')
        self.assertEqual(message.language, 'mg')
        dispatch.assert_called_once_with(message.id)

    @override_settings(ENABLE_DEMO_ENDPOINTS=True)
    def test_send_message_in_demo_mode_without_external_thread_id(self):
        conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            title='Demo contact',
            language='fr',
            ai_enabled=False,
            assigned_to=self.agent,
        )
        response = self.client.post(
            f'/api/communications/conversations/{conversation.id}/send-message/',
            {'body': 'Test démo'},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        message = Message.objects.get(pk=response.data['id'])
        self.assertEqual(message.direction, 'OUT')
        self.assertEqual(message.status, 'SIMULATED')
        self.assertEqual(message.body, 'Test démo')

    def test_conversation_list_is_lightweight_and_detail_contains_messages(self):
        Message.objects.create(
            company=self.company, conversation=self.conversation, direction='IN',
            sender_name='Fara', body='Salama', is_read=False,
        )
        listing = self.client.get('/api/communications/conversations/?page_size=20')
        self.assertEqual(listing.status_code, 200, listing.data)
        row = listing.data['results'][0]
        self.assertNotIn('messages', row)
        self.assertEqual(row['unread_count'], 1)
        self.assertEqual(row['last_message_preview'], 'Salama')
        detail = self.client.get(f'/api/communications/conversations/{self.conversation.id}/')
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(len(detail.data['messages']), 1)

    def test_demo_conversation_hidden_when_real_conversation_exists(self):
        demo_conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            title='Demo conversation',
            language='fr',
        )
        real_conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            external_thread_id='261340001234',
            title='Real conversation',
            language='fr',
            assigned_to=self.agent,
        )
        response = self.client.get('/api/communications/conversations/?page_size=20')
        self.assertEqual(response.status_code, 200, response.data)
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(real_conversation.id, ids)
        self.assertNotIn(demo_conversation.id, ids)

    @override_settings(WHATSAPP_ACCESS_TOKEN='env-token', WHATSAPP_PHONE_NUMBER_ID='')
    def test_connect_accepts_env_token_with_id_entered_in_ui(self):
        integration = ChannelIntegration.objects.create(
            company=self.company, channel='WHATSAPP', name='WhatsApp', is_active=False
        )
        response = self.client.post(
            f'/api/communications/integrations/{integration.id}/connect/',
            {'external_id': 'PHONE-UI', 'is_active': True, 'test_mode': False},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        integration.refresh_from_db()
        self.assertEqual(integration.external_id, 'PHONE-UI')
        self.assertTrue(integration.is_active)
        status_response = self.client.get('/api/communications/integrations/status/')
        whatsapp = next(row for row in status_response.data['channels'] if row['channel'] == 'WHATSAPP')
        self.assertEqual(whatsapp['external_id'], 'PHONE-UI')
        self.assertTrue(whatsapp['can_send'])

    def test_cashier_can_read_safe_integration_status_but_cannot_manage_channels(self):
        cashier = User.objects.create_user(
            'v52-cashier', password='x', company=self.company, role='CASHIER'
        )
        client = APIClient()
        client.force_authenticate(cashier)
        status_response = client.get('/api/communications/integrations/status/')
        self.assertEqual(status_response.status_code, 200, status_response.data)
        self.assertIn('payment', status_response.data)
        list_response = client.get('/api/communications/integrations/')
        self.assertEqual(list_response.status_code, 403, list_response.data)

    @override_settings(
        META_GRAPH_BASE_URL='https://graph.test', META_GRAPH_VERSION='v99.0',
        WHATSAPP_ACCESS_TOKEN='token', WHATSAPP_PHONE_NUMBER_ID='phone-id',
    )
    @patch('communications.meta.requests.post')
    def test_whatsapp_provider_payload_is_real_send_api_shape(self, post):
        response = Mock(ok=True, status_code=200, text='')
        response.json.return_value = {'messages': [{'id': 'wamid.out.1'}]}
        post.return_value = response
        result = send_whatsapp_text(recipient='261340001234', text='Bonjour')
        self.assertEqual(result['messages'][0]['id'], 'wamid.out.1')
        args, kwargs = post.call_args
        self.assertEqual(args[0], 'https://graph.test/v99.0/phone-id/messages')
        self.assertEqual(kwargs['json']['to'], '261340001234')
        self.assertEqual(kwargs['json']['messaging_product'], 'whatsapp')
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer token')

    @override_settings(
        META_GRAPH_BASE_URL='https://graph.test', META_GRAPH_VERSION='v99.0',
        MESSENGER_PAGE_ACCESS_TOKEN='page-token', MESSENGER_PAGE_ID='page-id',
    )
    @patch('communications.meta.requests.post')
    def test_messenger_provider_payload_is_real_send_api_shape(self, post):
        response = Mock(ok=True, status_code=200, text='')
        response.json.return_value = {'recipient_id': 'psid-1', 'message_id': 'mid.1'}
        post.return_value = response
        result = send_messenger_text(recipient='psid-1', text='Bonjour')
        self.assertEqual(result['message_id'], 'mid.1')
        args, kwargs = post.call_args
        self.assertEqual(args[0], 'https://graph.test/v99.0/page-id/messages')
        self.assertEqual(kwargs['json']['recipient']['id'], 'psid-1')
        self.assertEqual(kwargs['json']['messaging_type'], 'RESPONSE')
        self.assertEqual(kwargs['params']['access_token'], 'page-token')

    @patch('communications.tasks.send_message_task.apply_async', side_effect=RuntimeError('redis down'))
    @patch('communications.tasks.send_outgoing_message', return_value={'messages': [{'id': 'sync-id'}]})
    def test_send_dispatch_falls_back_when_broker_is_down(self, send_sync, _apply_async):
        message = Message.objects.create(
            company=self.company, conversation=self.conversation, direction='OUT',
            sender_name='Agent', body='Test', status='QUEUED', is_read=True,
        )
        result = dispatch_send_message(message.id)
        self.assertEqual(result['mode'], 'synchronous-fallback')
        send_sync.assert_called_once()


class MetaAutomaticReplyEndToEndTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Meta E2E', slug='meta-e2e')
        self.agent = User.objects.create_user('meta-e2e-agent', password='x', company=self.company, role='AGENT')
        Product.objects.create(
            company=self.company, sku='ACER-A5', name='Acer Aspire 5', sale_price=2950000, stock=7
        )
        self.integration = ChannelIntegration.objects.create(
            company=self.company,
            channel='WHATSAPP',
            name='WhatsApp réel simulé',
            external_id='PHONE-E2E',
            credentials={'access_token': 'token-e2e'},
            is_active=True,
            test_mode=False,
        )

    @override_settings(META_APP_SECRET='secret', CELERY_TASK_ALWAYS_EAGER=True)
    @patch('communications.meta.requests.post')
    def test_phone_message_is_stored_without_automatic_ai_send(self, post):
        payload = {
            'entry': [{'changes': [{'value': {
                'metadata': {'phone_number_id': 'PHONE-E2E'},
                'contacts': [{'wa_id': '261340009999', 'profile': {'name': 'Fara'}}],
                'messages': [{
                    'from': '261340009999', 'id': 'wamid.in.mg', 'type': 'text',
                    'text': {'body': 'Salama, za ividy Acer Aspire 5, mbola misy ve?'},
                }],
            }}]}],
        }
        raw = json.dumps(payload).encode()
        signature = 'sha256=' + hmac.new(b'secret', raw, hashlib.sha256).hexdigest()
        client = APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            response = client.generic(
                'POST', '/api/communications/webhooks/WHATSAPP/', raw,
                content_type='application/json', HTTP_X_HUB_SIGNATURE_256=signature,
            )
        self.assertEqual(response.status_code, 200, response.data)
        incoming = Message.objects.get(external_id='wamid.in.mg')
        self.assertEqual(incoming.language, 'mg')
        self.assertEqual(incoming.conversation.mode, 'HUMAN')
        self.assertFalse(incoming.conversation.ai_enabled)
        self.assertFalse(Message.objects.filter(conversation=incoming.conversation, direction='OUT').exists())
        post.assert_not_called()

from django.test import TestCase, override_settings
from django.core.management import call_command
from io import StringIO
from unittest.mock import patch


class CheckIntegrationsCommandTests(TestCase):
    def test_whatsapp_missing_env(self):
        out = StringIO()
        with override_settings(WHATSAPP_ACCESS_TOKEN='', WHATSAPP_PHONE_NUMBER_ID=''):
            call_command('check_integrations', '--channel', 'whatsapp', stdout=out)
        output = out.getvalue()
        self.assertIn('ÉCHEC', output)
        self.assertIn('WHATSAPP_ACCESS_TOKEN', output)

    @patch('communications.management.commands.check_integrations.get_whatsapp_phone_profile')
    def test_whatsapp_ok(self, mock_profile):
        mock_profile.return_value = {'display_phone_number': '+261340000000'}
        out = StringIO()
        with override_settings(WHATSAPP_ACCESS_TOKEN='token', WHATSAPP_PHONE_NUMBER_ID='PHONE-1'):
            call_command('check_integrations', '--channel', 'whatsapp', stdout=out)
        output = out.getvalue()
        self.assertIn('OK', output)

    def test_payment_demo_ok(self):
        out = StringIO()
        with override_settings(PAYMENT_PROVIDER='demo'):
            call_command('check_integrations', '--channel', 'payment', stdout=out)
        output = out.getvalue()
        self.assertIn('OK', output)

    def test_payment_papi_missing_key(self):
        out = StringIO()
        with override_settings(PAYMENT_PROVIDER='papi', PAYMENT_API_URL='https://api.papi.mg', PAYMENT_API_KEY=''):
            call_command('check_integrations', '--channel', 'payment', stdout=out)
        output = out.getvalue()
        self.assertIn('ÉCHEC', output)

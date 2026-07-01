from django.test import TestCase
from rest_framework.test import APIClient

from .models import Company, User


class AccountTests(TestCase):
    def setUp(self):
        self.a = Company.objects.create(name='A', slug='a')
        self.b = Company.objects.create(name='B', slug='b')
        self.manager = User.objects.create_user(
            'manager', password='Pass12345!', company=self.a, role='MANAGER'
        )
        self.agent = User.objects.create_user(
            'agent', password='Pass12345!', company=self.a, role='AGENT'
        )
        self.other = User.objects.create_user(
            'other', password='Pass12345!', company=self.b, role='MANAGER'
        )

    def test_token_login(self):
        response = APIClient().post(
            '/api/auth/token/',
            {'username': 'manager', 'password': 'Pass12345!'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)

    def test_user_isolation(self):
        client = APIClient()
        client.force_authenticate(self.manager)
        response = client.get('/api/users/')
        self.assertEqual(response.status_code, 200)
        ids = [item['id'] for item in response.data['results']]
        self.assertNotIn(self.other.id, ids)

    def test_agent_cannot_manage_users(self):
        client = APIClient()
        client.force_authenticate(self.agent)
        self.assertEqual(client.get('/api/users/').status_code, 403)

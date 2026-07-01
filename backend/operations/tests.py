from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Company, User
from .models import Notification


class NotificationReadTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Notifications', slug='notifications')
        self.user = User.objects.create_user('notify-agent', password='x', company=self.company, role='AGENT')
        self.other = User.objects.create_user('notify-other', password='x', company=self.company, role='AGENT')
        self.first = Notification.objects.create(
            company=self.company, recipient=self.user, kind='MESSAGE', title='Premier', target_path='/inbox'
        )
        self.second = Notification.objects.create(
            company=self.company, recipient=self.user, kind='PAYMENT', title='Second', target_path='/orders'
        )
        self.foreign = Notification.objects.create(
            company=self.company, recipient=self.other, kind='INFO', title='Autre'
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_clicking_notification_marks_only_that_notification_read(self):
        response = self.client.post(f'/api/operations/notifications/{self.first.id}/mark-read/')
        self.assertEqual(response.status_code, 200, response.data)
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertTrue(self.first.is_read)
        self.assertFalse(self.second.is_read)
        summary = self.client.get('/api/operations/notifications/summary/')
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data['unread'], 1)

    def test_mark_all_read_is_scoped_to_current_actor(self):
        response = self.client.post('/api/operations/notifications/mark-all-read/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Notification.objects.filter(recipient=self.user, is_read=False).exists())
        self.foreign.refresh_from_db()
        self.assertFalse(self.foreign.is_read)

from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import Company,User
class ReportTests(TestCase):
    def test_dashboard_currency(self):
        co=Company.objects.create(name='Demo',slug='report'); u=User.objects.create_user('u',password='x',company=co,role='ADMIN'); c=APIClient(); c.force_authenticate(u)
        r=c.get('/api/reports/dashboard/'); self.assertEqual(r.status_code,200); self.assertEqual(r.data['currency'],'MGA')

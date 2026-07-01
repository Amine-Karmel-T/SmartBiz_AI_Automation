from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import Company,User
from operations.models import Task
from .models import AutomationRule
class AutomationTests(TestCase):
    def test_manual_rule_creates_task(self):
        co=Company.objects.create(name='Demo',slug='auto'); u=User.objects.create_user('u',password='x',company=co,role='ADMIN')
        rule=AutomationRule.objects.create(company=co,name='Test',actions=[{'type':'CREATE_TASK','title':'Auto task'}])
        c=APIClient(); c.force_authenticate(u); r=c.post(f'/api/automations/rules/{rule.id}/run/'); self.assertEqual(r.status_code,200); self.assertTrue(Task.objects.filter(company=co,title='Auto task').exists())

from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import Company,User
from .models import Customer
class CRMTests(TestCase):
    def setUp(self):
        self.a=Company.objects.create(name='A',slug='ca'); self.b=Company.objects.create(name='B',slug='cb')
        self.u=User.objects.create_user('u',password='x',company=self.a,role='ADMIN')
        self.foreign=Customer.objects.create(company=self.b,first_name='Invisible')
        self.c=APIClient(); self.c.force_authenticate(self.u)
    def test_create_customer_attaches_company(self):
        r=self.c.post('/api/crm/customers/',{'first_name':'Jean','phone':'123'},format='json'); self.assertEqual(r.status_code,201); self.assertEqual(Customer.objects.get(id=r.data['id']).company,self.a)
    def test_tenant_filter(self):
        r=self.c.get('/api/crm/customers/'); self.assertFalse(any(x['id']==self.foreign.id for x in r.data['results']))
    def test_excel_export(self):
        Customer.objects.create(company=self.a,first_name='Excel'); r=self.c.get('/api/crm/customers/export_excel/'); self.assertEqual(r.status_code,200); self.assertIn('spreadsheetml',r['Content-Type'])

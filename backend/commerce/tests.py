from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Company, User
from crm.models import Customer
from operations.models import Notification

from .models import CashClosure, Invoice, InvoiceItem, Order, Payment, PaymentPushRequest, Product, StockMovement


class CommerceTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Demo', slug='demo', currency='MGA')
        self.manager = User.objects.create_user(
            'manager', password='x', company=self.company, role='MANAGER'
        )
        self.agent = User.objects.create_user(
            'agent', password='x', company=self.company, role='AGENT'
        )
        self.cashier = User.objects.create_user(
            'caisse', password='x', company=self.company, role='CASHIER'
        )
        self.customer = Customer.objects.create(
            company=self.company, first_name='Jean', phone='0340000000'
        )
        self.product = Product.objects.create(
            company=self.company,
            sku='P1',
            name='Ordinateur',
            sale_price=100000,
            purchase_price=70000,
            stock=10,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.manager)

    def test_invoice_calculation_mga(self):
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-1',
            issue_date=date.today(),
            discount=10000,
            tax=5000,
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            product=self.product,
            description='Produit',
            quantity=2,
            unit_price=100000,
        )
        invoice.recalculate()
        self.assertEqual(invoice.total, Decimal('195000'))
        self.assertEqual(invoice.company.currency, 'MGA')

    def test_partial_then_full_payment(self):
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-2',
            issue_date=date.today(),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            description='Service',
            quantity=1,
            unit_price=200000,
        )
        invoice.recalculate()
        Payment.objects.create(
            company=self.company,
            invoice=invoice,
            amount=50000,
            paid_at=timezone.now(),
        )
        invoice.recalculate()
        self.assertEqual(invoice.status, 'PARTIAL')
        self.assertEqual(invoice.balance, 150000)
        Payment.objects.create(
            company=self.company,
            invoice=invoice,
            amount=150000,
            paid_at=timezone.now(),
        )
        invoice.recalculate()
        self.assertEqual(invoice.status, 'PAID')
        self.assertEqual(invoice.balance, 0)

    def test_stock_movement(self):
        movement = StockMovement.objects.create(
            company=self.company,
            product=self.product,
            movement_type='OUT',
            quantity=3,
        )
        movement.apply()
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 7)

    def test_invoice_pdf(self):
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-PDF',
            issue_date=date.today(),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            description='Service',
            quantity=1,
            unit_price=200000,
        )
        invoice.recalculate()
        response = self.client.get(f'/api/commerce/invoices/{invoice.id}/pdf/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertGreater(len(response.content), 2500)

        order = Order.objects.create(
            company=self.company,
            customer=self.customer,
            agent=self.agent,
            invoice=invoice,
            number='CMD-PDF',
            status=Order.Status.PAID,
        )
        inline = self.client.get(
            f'/api/commerce/orders/{order.id}/invoice/?disposition=inline'
        )
        self.assertEqual(inline.status_code, 200)
        self.assertEqual(inline['Content-Type'], 'application/pdf')
        self.assertIn('inline;', inline['Content-Disposition'])
        self.assertTrue(inline.content.startswith(b'%PDF'))

    def test_order_agent_to_cashier_full_workflow(self):
        agent_client = APIClient()
        agent_client.force_authenticate(self.agent)
        create_response = agent_client.post(
            '/api/commerce/orders/',
            {
                'customer': self.customer.id,
                'channel': 'WHATSAPP',
                'delivery_mode': 'RETRAIT',
                'discount': 0,
                'notes': '',
                'items': [
                    {
                        'product': self.product.id,
                        'description': self.product.name,
                        'quantity': 2,
                        'unit_price': 100000,
                    }
                ],
            },
            format='json',
        )
        self.assertEqual(create_response.status_code, 201, create_response.data)
        order_id = create_response.data['id']

        send_response = agent_client.post(
            f'/api/commerce/orders/{order_id}/send-to-cashier/', {}, format='json'
        )
        self.assertEqual(send_response.status_code, 200, send_response.data)
        self.assertEqual(send_response.data['status'], 'AWAITING_PAYMENT')
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.cashier, kind='CASHIER_ORDER', target_id=order_id
            ).exists()
        )

        cashier_client = APIClient()
        cashier_client.force_authenticate(self.cashier)
        payment_response = cashier_client.post(
            f'/api/commerce/orders/{order_id}/checkout/',
            {'amount': 200000, 'method': 'CASH', 'reference': 'TEST-CASH'},
            format='json',
        )
        self.assertEqual(payment_response.status_code, 200, payment_response.data)
        self.assertEqual(payment_response.data['status'], 'PAID')
        self.assertTrue(payment_response.data['receipt_number'])

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.cashier, self.cashier)
        self.assertTrue(order.stock_deducted)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.agent, kind='PAYMENT', target_id=order_id
            ).exists()
        )

        receipt_response = cashier_client.get(
            f'/api/commerce/orders/{order_id}/receipt/'
        )
        self.assertEqual(receipt_response.status_code, 200)
        self.assertTrue(receipt_response.content.startswith(b'%PDF'))


    def test_mobile_money_push_full_workflow(self):
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-PUSH',
            issue_date=date.today(),
            status='SENT',
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            product=self.product,
            description=self.product.name,
            quantity=1,
            unit_price=100000,
        )
        invoice.recalculate()
        order = Order.objects.create(
            company=self.company,
            number='CMD-PUSH',
            customer=self.customer,
            agent=self.agent,
            invoice=invoice,
            status='AWAITING_PAYMENT',
            total=100000,
        )
        cashier_client = APIClient()
        cashier_client.force_authenticate(self.cashier)
        start = cashier_client.post(
            f'/api/commerce/orders/{order.id}/initiate-push/',
            {'provider': 'MVOLA', 'phone': '0340000000', 'amount': 100000},
            format='json',
        )
        self.assertEqual(start.status_code, 201, start.data)
        order.refresh_from_db()
        self.assertEqual(order.status, 'PUSH_PENDING')
        push = PaymentPushRequest.objects.get(pk=start.data['push']['id'])
        self.assertEqual(push.status, 'PENDING')

        confirm = cashier_client.post(
            f'/api/commerce/orders/{order.id}/confirm-push/', {'request_id': push.id}, format='json'
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)
        order.refresh_from_db()
        push.refresh_from_db()
        self.assertEqual(order.status, 'PAID')
        self.assertEqual(push.status, 'APPROVED')
        self.assertEqual(order.amount_paid, Decimal('100000'))

    def test_manager_cannot_checkout(self):
        order = Order.objects.create(
            company=self.company,
            number='CMD-MANAGER-DENIED',
            customer=self.customer,
            agent=self.agent,
            status='AWAITING_PAYMENT',
            total=100000,
        )
        response = self.client.post(
            f'/api/commerce/orders/{order.id}/checkout/',
            {'amount': 100000, 'method': 'CASH'},
            format='json',
        )
        self.assertEqual(response.status_code, 403)


    def test_cashier_can_close_cash_once_per_day(self):
        invoice = Invoice.objects.create(
            company=self.company, customer=self.customer, number='FAC-CLOSE', issue_date=date.today()
        )
        InvoiceItem.objects.create(invoice=invoice, description='Produit', quantity=1, unit_price=100000)
        invoice.recalculate()
        Payment.objects.create(
            company=self.company, invoice=invoice, amount=100000, paid_at=timezone.now(), method='CASH'
        )
        cashier_client = APIClient()
        cashier_client.force_authenticate(self.cashier)
        response = cashier_client.post(
            '/api/commerce/cash-closures/',
            {'counted_cash': 99000, 'notes': 'Écart justifié'},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data['theoretical_cash']), Decimal('100000'))
        self.assertEqual(Decimal(response.data['difference']), Decimal('-1000'))
        self.assertEqual(CashClosure.objects.count(), 1)
        duplicate = cashier_client.post(
            '/api/commerce/cash-closures/', {'counted_cash': 100000}, format='json'
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_manager_cannot_close_cash(self):
        response = self.client.post(
            '/api/commerce/cash-closures/', {'counted_cash': 0}, format='json'
        )
        self.assertEqual(response.status_code, 403)

    def test_agent_cannot_checkout(self):
        order = Order.objects.create(
            company=self.company,
            number='CMD-TEST',
            customer=self.customer,
            agent=self.agent,
            status='AWAITING_PAYMENT',
            total=100000,
        )
        agent_client = APIClient()
        agent_client.force_authenticate(self.agent)
        response = agent_client.post(
            f'/api/commerce/orders/{order.id}/checkout/',
            {'amount': 100000, 'method': 'CASH'},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

class CashierJwtRegressionTests(TestCase):
    """Regression: a real JWT issued to caisse must authorize checkout."""

    def setUp(self):
        self.company = Company.objects.create(name='JWT Demo', slug='jwt-demo', currency='MGA')
        self.agent = User.objects.create_user(
            'jwt-agent', password='Demo1234!', company=self.company, role='AGENT'
        )
        self.cashier = User.objects.create_user(
            'jwt-caisse', password='Demo1234!', company=self.company, role='CASHIER'
        )
        self.customer = Customer.objects.create(company=self.company, first_name='Client JWT')
        self.product = Product.objects.create(
            company=self.company,
            sku='JWT-P1',
            name='Produit JWT',
            sale_price=100000,
            purchase_price=70000,
            stock=2,
        )
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-JWT-1',
            issue_date=date.today(),
            status='SENT',
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            product=self.product,
            description=self.product.name,
            quantity=1,
            unit_price=100000,
        )
        invoice.recalculate()
        self.order = Order.objects.create(
            company=self.company,
            number='CMD-JWT-1',
            customer=self.customer,
            agent=self.agent,
            invoice=invoice,
            status='AWAITING_PAYMENT',
            subtotal=100000,
            total=100000,
        )
        from .models import OrderItem
        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            description=self.product.name,
            quantity=1,
            unit_price=100000,
        )

    def test_cashier_checkout_with_real_jwt(self):
        token_client = APIClient()
        token_response = token_client.post(
            '/api/auth/token/',
            {'username': 'jwt-caisse', 'password': 'Demo1234!'},
            format='json',
        )
        self.assertEqual(token_response.status_code, 200, token_response.data)
        token_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}")
        me = token_client.get('/api/users/me/')
        self.assertEqual(me.status_code, 200, me.data)
        self.assertEqual(me.data['role'], 'CASHIER')
        response = token_client.post(
            f'/api/commerce/orders/{self.order.id}/checkout/',
            {'amount': 100000, 'method': 'CASH', 'reference': 'JWT-CASH'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], 'PAID')

class ProductManagementTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Products Demo', slug='products-demo', currency='MGA')
        self.manager = User.objects.create_user(
            'products-manager', password='Demo1234!', company=self.company, role='MANAGER'
        )
        self.agent = User.objects.create_user(
            'products-agent', password='Demo1234!', company=self.company, role='AGENT'
        )

    def test_manager_can_create_and_soft_delete_product(self):
        client = APIClient()
        client.force_authenticate(self.manager)
        created = client.post(
            '/api/commerce/products/',
            {
                'sku': 'NEW-P1',
                'barcode': '',
                'name': 'Nouveau produit',
                'description': '',
                'category': 'Accessoires',
                'brand': 'SmartBiz',
                'image_key': 'generic',
                'product_type': 'PRODUCT',
                'sale_price': 150000,
                'purchase_price': 100000,
                'stock': 5,
                'low_stock_threshold': 1,
                'warranty_months': 6,
                'is_active': True,
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201, created.data)
        product_id = created.data['id']
        deleted = client.delete(f'/api/commerce/products/{product_id}/')
        self.assertEqual(deleted.status_code, 204)
        product = Product.objects.get(pk=product_id)
        self.assertFalse(product.is_active)
        listing = client.get('/api/commerce/products/?page_size=100')
        ids = [item['id'] for item in listing.data['results']]
        self.assertNotIn(product_id, ids)

    def test_agent_cannot_create_or_delete_product(self):
        product = Product.objects.create(
            company=self.company,
            sku='LOCKED-P1',
            name='Produit protégé',
            sale_price=100000,
            stock=3,
        )
        client = APIClient()
        client.force_authenticate(self.agent)
        created = client.post(
            '/api/commerce/products/',
            {
                'sku': 'NOPE',
                'name': 'Interdit',
                'category': 'Test',
                'product_type': 'PRODUCT',
                'sale_price': 1,
                'purchase_price': 0,
                'stock': 1,
                'low_stock_threshold': 0,
                'warranty_months': 0,
                'image_key': 'generic',
                'is_active': True,
            },
            format='json',
        )
        self.assertEqual(created.status_code, 403)
        deleted = client.delete(f'/api/commerce/products/{product.id}/')
        self.assertEqual(deleted.status_code, 403)
        product.refresh_from_db()
        self.assertTrue(product.is_active)


class SeededDemoCheckoutTests(TestCase):
    """Regression test for the exact CMD-DEMO-0001 checkout shown in the UI."""

    def test_seeded_demo_order_cash_checkout(self):
        from django.core.management import call_command

        call_command('seed_demo', verbosity=0)
        cashier = User.objects.get(username='caisse')
        order = Order.objects.get(number='CMD-DEMO-0001')
        client = APIClient()
        token = client.post(
            '/api/auth/token/',
            {'username': cashier.username, 'password': 'Demo1234!'},
            format='json',
        )
        self.assertEqual(token.status_code, 200, token.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.data['access']}")
        response = client.post(
            f'/api/commerce/orders/{order.id}/checkout/',
            {'amount': int(order.balance), 'method': 'CASH', 'reference': 'DEMO-CASH'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, getattr(response, 'data', None))
        self.assertEqual(response.data['status'], 'PAID')
        self.assertTrue(response.data['receipt_number'])

class PapiWebhookTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Papi Demo', slug='papi-demo')
        self.cashier = User.objects.create_user('papi-cashier', password='x', company=self.company, role='CASHIER')
        self.agent = User.objects.create_user('papi-agent', password='x', company=self.company, role='AGENT')
        self.customer = Customer.objects.create(company=self.company, first_name='Papi Client')
        self.product = Product.objects.create(company=self.company, sku='PAPI-P1', name='SSD', sale_price=300000, stock=3)
        self.invoice = Invoice.objects.create(company=self.company, customer=self.customer, number='FAC-PAPI', issue_date=date.today())
        InvoiceItem.objects.create(invoice=self.invoice, product=self.product, description='SSD', quantity=1, unit_price=300000)
        self.invoice.recalculate()
        self.order = Order.objects.create(
            company=self.company, number='CMD-PAPI', customer=self.customer, agent=self.agent,
            invoice=self.invoice, status='PUSH_PENDING', subtotal=300000, total=300000,
        )
        from .models import OrderItem, PaymentPushRequest
        OrderItem.objects.create(order=self.order, product=self.product, description='SSD', quantity=1, unit_price=300000)
        self.push = PaymentPushRequest.objects.create(
            company=self.company, order=self.order, provider='MVOLA', phone='0340000000',
            amount=300000, external_reference='PUSH-PAPI-1', notification_token='TOKEN-1',
            requested_by=self.cashier,
        )

    def test_papi_webhook_success_is_idempotent(self):
        payload = {
            'paymentStatus': 'SUCCESS', 'paymentMethod': 'MVOLA', 'currency': 'MGA',
            'amount': 300000, 'merchantPaymentReference': 'PAPI-MERCHANT-1',
            'paymentReference': 'PUSH-PAPI-1', 'notificationToken': 'TOKEN-1',
        }
        client = APIClient()
        first = client.post('/api/commerce/payment-webhooks/papi/', payload, format='json')
        self.assertEqual(first.status_code, 200, first.data)
        second = client.post('/api/commerce/payment-webhooks/papi/', payload, format='json')
        self.assertEqual(second.status_code, 200, second.data)
        self.assertTrue(second.data['idempotent'])
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'PAID')
        self.assertEqual(Payment.objects.filter(invoice=self.invoice).count(), 1)

    def test_papi_webhook_rejects_wrong_token(self):
        response = APIClient().post('/api/commerce/payment-webhooks/papi/', {
            'paymentStatus': 'SUCCESS', 'currency': 'MGA', 'amount': 300000,
            'paymentReference': 'PUSH-PAPI-1', 'notificationToken': 'WRONG',
        }, format='json')
        self.assertEqual(response.status_code, 403)

from django.test import override_settings


class PapiWebhookRegressionTests(CommerceTests):
    @override_settings(PAYMENT_PROVIDER='papi')
    def test_generic_payment_link_maps_actual_mobile_money_method(self):
        invoice = Invoice.objects.create(
            company=self.company,
            customer=self.customer,
            number='FAC-PAPI-LINK',
            issue_date=date.today(),
            status='SENT',
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            product=self.product,
            description=self.product.name,
            quantity=1,
            unit_price=100000,
        )
        invoice.recalculate()
        order = Order.objects.create(
            company=self.company,
            number='CMD-PAPI-LINK',
            customer=self.customer,
            agent=self.agent,
            invoice=invoice,
            status=Order.Status.PUSH_PENDING,
            subtotal=100000,
            total=100000,
        )
        push = PaymentPushRequest.objects.create(
            company=self.company,
            order=order,
            provider=PaymentPushRequest.Provider.PAPI_LINK,
            phone='0340000000',
            amount=100000,
            external_reference='PAPI-LINK-REF',
            notification_token='secure-notification-token',
        )
        response = APIClient().post('/api/commerce/payment-webhooks/papi/', {
            'paymentReference': push.external_reference,
            'notificationToken': push.notification_token,
            'paymentStatus': 'SUCCESS',
            'paymentMethod': 'ARTEL_MONEY',
            'currency': 'MGA',
            'amount': 100000,
            'merchantPaymentReference': 'MERCHANT-123',
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        payment = Payment.objects.get(invoice=invoice)
        self.assertEqual(payment.method, 'AIRTEL_MONEY')

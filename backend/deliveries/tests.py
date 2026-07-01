from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Company, User
from commerce.models import Invoice, InvoiceItem, Order, OrderItem, Product
from crm.models import Customer
from operations.models import Notification

from .models import CashRemittance, Delivery


class DeliveryFlowTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Demo', slug='demo')
        self.agent = User.objects.create_user('agentx', password='pass12345', company=self.company, role='AGENT')
        self.cashier = User.objects.create_user('cashierx', password='pass12345', company=self.company, role='CASHIER')
        self.courier = User.objects.create_user('courierx', password='pass12345', company=self.company, role='DELIVERY')
        self.manager = User.objects.create_user('managerx', password='pass12345', company=self.company, role='MANAGER')
        self.customer = Customer.objects.create(company=self.company, first_name='Jean', phone='0340000000')
        self.product = Product.objects.create(company=self.company, sku='P1', name='PC', sale_price=1000, purchase_price=700, stock=5)
        self.order = Order.objects.create(company=self.company, number='CMD-T1', customer=self.customer, agent=self.agent, status='AWAITING_PAYMENT')
        OrderItem.objects.create(order=self.order, product=self.product, description='PC', quantity=1, unit_price=1000)
        self.order.recalculate()
        invoice = Invoice.objects.create(company=self.company, customer=self.customer, number='FAC-T1', issue_date='2026-01-01')
        InvoiceItem.objects.create(invoice=invoice, product=self.product, description='PC', quantity=1, unit_price=1000)
        invoice.recalculate()
        self.order.invoice = invoice
        self.order.save()

    def auth(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def test_cod_delivery_then_cashier_reconciliation(self):
        response = self.auth(self.agent).post('/api/delivery/deliveries/', {
            'order_id': self.order.id,
            'payment_mode': 'CASH_ON_DELIVERY',
            'address': 'Analakely',
            'city': 'Antananarivo',
            'recipient_phone': '0340000000',
            'assigned_to': self.courier.id,
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        delivery = Delivery.objects.get(pk=response.data['id'])
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/')
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/start/')
        response = self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/confirm/', {
            'confirmation_code': delivery.confirmation_code,
            'collected_amount': '1000',
            'proof_note': 'Remis au client',
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        remittance = CashRemittance.objects.get(delivery=delivery)
        notification = Notification.objects.get(
            recipient=self.cashier,
            kind=Notification.Kind.DELIVERY,
            target_id=remittance.id,
        )
        self.assertEqual(
            notification.target_path,
            f'/cashier/remittances?remittance={remittance.id}',
        )
        response = self.auth(self.cashier).post(f'/api/delivery/cash-remittances/{remittance.id}/confirm/', {'reference': 'CAISSE-1'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'DELIVERED')
        self.assertEqual(self.order.amount_paid, Decimal('1000'))

    def test_manager_cannot_confirm_remittance(self):
        delivery = Delivery.objects.create(
            company=self.company,
            order=self.order,
            assigned_to=self.courier,
            address='Test',
            payment_mode='CASH_ON_DELIVERY',
            amount_to_collect=1000,
        )
        remittance = CashRemittance.objects.create(company=self.company, delivery=delivery, courier=self.courier, amount=1000)
        response = self.auth(self.manager).post(f'/api/delivery/cash-remittances/{remittance.id}/confirm/')
        self.assertEqual(response.status_code, 403)

    def test_manager_is_read_only_for_delivery_creation(self):
        response = self.auth(self.manager).post('/api/delivery/deliveries/', {
            'order_id': self.order.id,
            'payment_mode': 'CASH_ON_DELIVERY',
            'address': 'Analakely',
        }, format='json')
        self.assertEqual(response.status_code, 403)

    def test_cannot_assign_courier_from_another_company(self):
        other = Company.objects.create(name='Autre', slug='autre')
        other_courier = User.objects.create_user(
            'courier-other', password='pass12345', company=other, role='DELIVERY'
        )
        response = self.auth(self.agent).post('/api/delivery/deliveries/', {
            'order_id': self.order.id,
            'payment_mode': 'CASH_ON_DELIVERY',
            'address': 'Analakely',
            'assigned_to': other_courier.id,
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_failed_cod_delivery_restores_stock_and_can_be_reassigned(self):
        initial_stock = self.product.stock
        response = self.auth(self.agent).post('/api/delivery/deliveries/', {
            'order_id': self.order.id,
            'payment_mode': 'CASH_ON_DELIVERY',
            'address': 'Analakely',
            'assigned_to': self.courier.id,
        }, format='json')
        delivery = Delivery.objects.get(pk=response.data['id'])
        self.assertEqual(
            self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/').status_code,
            200,
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock - 1)
        response = self.auth(self.courier).post(
            f'/api/delivery/deliveries/{delivery.id}/fail/',
            {'reason': 'Client absent'},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        delivery.refresh_from_db()
        self.product.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(delivery.status, Delivery.Status.FAILED)
        self.assertEqual(self.product.stock, initial_stock)
        self.assertFalse(self.order.stock_deducted)
        response = self.auth(self.agent).post(
            f'/api/delivery/deliveries/{delivery.id}/assign/',
            {'courier_id': self.courier.id},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, Delivery.Status.ASSIGNED)

from communications.models import Conversation, Message


class DeliveryConfirmationRegressionTests(DeliveryFlowTests):
    def _create_delivery(self):
        response = self.auth(self.agent).post('/api/delivery/deliveries/', {
            'order_id': self.order.id,
            'payment_mode': 'CASH_ON_DELIVERY',
            'address': 'Analakely',
            'city': 'Antananarivo',
            'recipient_phone': '0340000000',
            'assigned_to': self.courier.id,
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return Delivery.objects.get(pk=response.data['id'])

    def test_wrong_client_code_attempt_is_persisted(self):
        delivery = self._create_delivery()
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/')
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/start/')
        response = self.auth(self.courier).post(
            f'/api/delivery/deliveries/{delivery.id}/confirm/',
            {'confirmation_code': '999999', 'collected_amount': '1000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.data)
        delivery.refresh_from_db()
        self.assertEqual(delivery.confirmation_attempts, 1)
        self.assertIsNotNone(delivery.last_confirmation_attempt_at)

    def test_confirmation_reuses_a_legacy_remittance_without_cancelling_transaction(self):
        delivery = self._create_delivery()
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/')
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/start/')

        legacy_company = Company.objects.create(name='Ancienne société', slug='ancienne-societe')
        remittance = CashRemittance.objects.create(
            company=legacy_company,
            delivery=delivery,
            courier=self.courier,
            amount=Decimal('1000'),
        )

        response = self.auth(self.courier).post(
            f'/api/delivery/deliveries/{delivery.id}/confirm/',
            {
                'confirmation_code': delivery.confirmation_code,
                'collected_amount': '1000',
                'proof_note': 'Remis au client',
            },
            format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        delivery.refresh_from_db()
        remittance.refresh_from_db()
        self.assertEqual(delivery.status, Delivery.Status.DELIVERED)
        self.assertEqual(remittance.company, self.company)

    def test_notification_error_does_not_cancel_a_confirmed_delivery(self):
        delivery = self._create_delivery()
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/')
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/start/')

        with patch('deliveries.services._notify', side_effect=RuntimeError('notification indisponible')):
            response = self.auth(self.courier).post(
                f'/api/delivery/deliveries/{delivery.id}/confirm/',
                {
                    'confirmation_code': delivery.confirmation_code,
                    'collected_amount': '1000',
                    'proof_note': 'Remis au client',
                },
                format='json',
            )

        self.assertEqual(response.status_code, 200, response.data)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, Delivery.Status.DELIVERED)

    def test_start_queues_confirmation_code_in_original_conversation(self):
        conversation = Conversation.objects.create(
            company=self.company,
            channel='WHATSAPP',
            external_thread_id='261340000000',
            customer=self.customer,
            title='WhatsApp client',
            assigned_to=self.agent,
            language='fr',
        )
        self.order.source_conversation = conversation
        self.order.save(update_fields=['source_conversation', 'updated_at'])
        delivery = self._create_delivery()
        self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/picked-up/')
        response = self.auth(self.courier).post(f'/api/delivery/deliveries/{delivery.id}/start/')
        self.assertEqual(response.status_code, 200, response.data)
        delivery.refresh_from_db()
        queued = Message.objects.filter(
            conversation=conversation,
            metadata__delivery_confirmation_id=delivery.id,
        ).first()
        self.assertIsNotNone(queued)
        self.assertIn(delivery.confirmation_code, queued.body)
        self.assertIsNotNone(delivery.confirmation_sent_at)

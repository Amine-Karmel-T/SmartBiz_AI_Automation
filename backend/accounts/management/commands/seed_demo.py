from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Company, User
from automations.models import AutomationRule
from commerce.models import (
    Expense,
    Invoice,
    InvoiceItem,
    Order,
    OrderItem,
    Payment,
    Product,
)
from communications.models import ChannelIntegration, Conversation, Message
from crm.models import Customer
from operations.models import Notification, Task
from deliveries.models import Delivery, DeliveryEvent


PRODUCTS = [
    ('LAP-LEN-E14', 'Lenovo ThinkPad E14', 'Ordinateurs portables', 'Lenovo', 4200000, 3500000, 8, 2, 12),
    ('LAP-HP-450', 'HP ProBook 450 G10', 'Ordinateurs portables', 'HP', 3950000, 3300000, 6, 2, 12),
    ('LAP-DELL-5440', 'Dell Latitude 5440', 'Ordinateurs portables', 'Dell', 4800000, 4050000, 5, 2, 12),
    ('LAP-ASUS-V15', 'Asus Vivobook 15', 'Ordinateurs portables', 'Asus', 3150000, 2600000, 10, 3, 12),
    ('LAP-ACER-A5', 'Acer Aspire 5', 'Ordinateurs portables', 'Acer', 2950000, 2450000, 7, 2, 12),
    ('MON-22-FHD', 'Écran LED 22 pouces Full HD', 'Écrans', 'AOC', 690000, 520000, 12, 3, 6),
    ('MON-24-IPS', 'Écran IPS 24 pouces', 'Écrans', 'LG', 920000, 740000, 9, 2, 12),
    ('SSD-256', 'SSD SATA 256 Go', 'Stockage', 'Kingston', 210000, 155000, 28, 5, 12),
    ('SSD-512', 'SSD NVMe 512 Go', 'Stockage', 'Crucial', 390000, 295000, 20, 5, 12),
    ('SSD-1TB', 'SSD NVMe 1 To', 'Stockage', 'Samsung', 680000, 545000, 11, 3, 12),
    ('RAM-8-DDR4', 'Mémoire RAM 8 Go DDR4', 'Composants', 'Kingston', 185000, 135000, 25, 5, 12),
    ('RAM-16-DDR4', 'Mémoire RAM 16 Go DDR4', 'Composants', 'Kingston', 340000, 260000, 14, 4, 12),
    ('MOU-LOG-M185', 'Souris sans fil Logitech M185', 'Accessoires', 'Logitech', 85000, 56000, 35, 8, 6),
    ('KEY-LOG-K120', 'Clavier Logitech K120', 'Accessoires', 'Logitech', 95000, 65000, 24, 6, 6),
    ('BAG-15', 'Sacoche ordinateur 15,6 pouces', 'Accessoires', 'SmartBiz', 120000, 78000, 30, 6, 3),
    ('HUB-USB-C', 'Hub USB-C 6 en 1', 'Accessoires', 'Ugreen', 245000, 175000, 16, 4, 6),
    ('WEB-CAM-FHD', 'Webcam Full HD 1080p', 'Accessoires', 'Logitech', 390000, 310000, 8, 2, 12),
    ('RTR-TP-ARCHER', 'Routeur Wi-Fi TP-Link Archer C6', 'Réseau', 'TP-Link', 350000, 270000, 13, 3, 12),
    ('SW-8-PORT', 'Switch réseau 8 ports Gigabit', 'Réseau', 'TP-Link', 280000, 205000, 9, 2, 12),
    ('CAB-RJ45-5', 'Câble réseau RJ45 5 mètres', 'Réseau', 'Generic', 45000, 25000, 45, 10, 1),
    ('PRN-HP-107A', 'Imprimante laser HP 107a', 'Impression', 'HP', 1250000, 1050000, 4, 2, 12),
    ('PRN-EP-L3250', 'Imprimante Epson EcoTank L3250', 'Impression', 'Epson', 1650000, 1380000, 5, 2, 12),
    ('TON-HP-107', 'Toner compatible HP 107', 'Impression', 'Compatible', 180000, 120000, 18, 4, 1),
    ('UPS-1200', 'Onduleur 1200 VA', 'Énergie', 'Mercury', 540000, 420000, 7, 2, 6),
    ('SRV-INSTALL', 'Installation et configuration informatique', 'Services', 'SmartBiz', 150000, 0, 0, 0, 0),
]


class Command(BaseCommand):
    help = 'Crée les données professionnelles de démonstration SmartBiz.'

    def handle(self, *args, **options):
        company, _ = Company.objects.get_or_create(
            slug='demo-madagascar',
            defaults={
                'name': 'TechNova Madagascar',
                'email': 'contact@technova.mg',
                'phone': '+261 34 00 000 00',
                'address': 'Antananarivo, Madagascar',
                'currency': 'MGA',
                'primary_color': '#1a73e8',
            },
        )
        company.name = 'TechNova Madagascar'
        company.currency = 'MGA'
        company.save(update_fields=['name', 'currency', 'updated_at'])

        channel_specs = [
            (
                'WHATSAPP',
                'WhatsApp Cloud API',
                settings.WHATSAPP_PHONE_NUMBER_ID,
                bool(settings.WHATSAPP_PHONE_NUMBER_ID and settings.WHATSAPP_ACCESS_TOKEN),
            ),
            (
                'MESSENGER',
                'Facebook Messenger',
                settings.MESSENGER_PAGE_ID,
                bool(settings.MESSENGER_PAGE_ID and settings.MESSENGER_PAGE_ACCESS_TOKEN),
            ),
        ]
        for channel, name, external_id, configured in channel_specs:
            integration = ChannelIntegration.objects.filter(company=company, channel=channel).first()
            if not integration:
                integration = ChannelIntegration(company=company, channel=channel, name=name)
            integration.name = name
            integration.external_id = external_id or integration.external_id
            integration.is_active = configured or integration.is_active
            integration.test_mode = False if configured else integration.test_mode
            integration.save()

        accounts = [
            ('agent', 'agent@demo.mg', 'AGENT', 'Hanitra', 'Rasolofonirina'),
            ('caisse', 'caisse@demo.mg', 'CASHIER', 'Miora', 'Rakotomalala'),
            ('manager', 'manager@demo.mg', 'MANAGER', 'Aina', 'Randrianarisoa'),
            ('livreur', 'livreur@demo.mg', 'DELIVERY', 'Toky', 'Razanakoto'),
        ]
        users = {}
        for username, email, role, first_name, last_name in accounts:
            user, _ = User.objects.get_or_create(username=username)
            user.email = email
            user.role = role
            user.company = company
            user.first_name = first_name
            user.last_name = last_name
            user.is_active = True
            user.is_staff = role == 'MANAGER'
            user.set_password('Demo1234!')
            user.save()
            users[role] = user

        User.objects.filter(company=company).exclude(username__in=['agent', 'caisse', 'manager', 'livreur']).update(is_active=False)

        walkin, _ = Customer.objects.get_or_create(
            company=company,
            code='CLIENT-COMPTOIR',
            defaults={'first_name': 'Client', 'last_name': 'comptoir'},
        )
        rakoto, _ = Customer.objects.get_or_create(
            company=company,
            phone='+261340000001',
            defaults={
                'first_name': 'Rakoto',
                'last_name': 'Jean',
                'email': 'rakoto@example.mg',
                'city': 'Antananarivo',
                'assigned_to': users['AGENT'],
                'preferred_language': 'fr',
            },
        )
        rasoa, _ = Customer.objects.get_or_create(
            company=company,
            phone='+261340000002',
            defaults={
                'first_name': 'Rasoa',
                'last_name': 'Marie',
                'email': 'rasoa@example.mg',
                'city': 'Fianarantsoa',
                'assigned_to': users['AGENT'],
                'preferred_language': 'mg',
            },
        )

        product_map = {}
        for sku, name, category, brand, sale_price, purchase_price, stock, threshold, warranty in PRODUCTS:
            product, product_created = Product.objects.get_or_create(company=company, sku=sku)
            product.name = name
            product.category = category
            product.brand = brand
            product.sale_price = sale_price
            product.purchase_price = purchase_price
            if product_created:
                product.stock = stock
            product.low_stock_threshold = threshold
            product.warranty_months = warranty
            product.product_type = 'SERVICE' if category == 'Services' else 'PRODUCT'
            product.image_key = sku.lower().replace('_', '-').replace(' ', '-')
            product.is_active = True
            product.save()
            product_map[sku] = product

        awaiting, awaiting_created = Order.objects.get_or_create(
            company=company,
            number='CMD-DEMO-0001',
            defaults={
                'customer': rakoto,
                'agent': users['AGENT'],
                'status': Order.Status.DRAFT,
                'channel': Order.Channel.STORE,
                'discount': 90000,
            },
        )
        if not awaiting.items.exists():
            OrderItem.objects.create(
                order=awaiting,
                product=product_map['LAP-LEN-E14'],
                description=product_map['LAP-LEN-E14'].name,
                quantity=1,
                unit_price=product_map['LAP-LEN-E14'].sale_price,
            )
            OrderItem.objects.create(
                order=awaiting,
                product=product_map['MOU-LOG-M185'],
                description=product_map['MOU-LOG-M185'].name,
                quantity=2,
                unit_price=product_map['MOU-LOG-M185'].sale_price,
            )
            OrderItem.objects.create(
                order=awaiting,
                product=product_map['BAG-15'],
                description=product_map['BAG-15'].name,
                quantity=1,
                unit_price=product_map['BAG-15'].sale_price,
            )
        awaiting.recalculate()
        if not awaiting.invoice_id:
            invoice = Invoice.objects.create(
                company=company,
                customer=rakoto,
                number='FAC-DEMO-0001',
                issue_date=date.today(),
                status='SENT',
                discount=awaiting.discount,
                notes=awaiting.number,
            )
            for item in awaiting.items.all():
                InvoiceItem.objects.create(
                    invoice=invoice,
                    product=item.product,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
            invoice.recalculate()
            awaiting.invoice = invoice
        if awaiting.status == Order.Status.DRAFT and awaiting.invoice_id:
            awaiting.status = Order.Status.AWAITING_PAYMENT
            awaiting.save(update_fields=['invoice', 'status', 'updated_at'])
        elif awaiting.invoice_id and awaiting_created:
            awaiting.save(update_fields=['invoice', 'updated_at'])

        paid, _ = Order.objects.get_or_create(
            company=company,
            number='CMD-DEMO-0002',
            defaults={
                'customer': rasoa,
                'agent': users['AGENT'],
                'cashier': users['CASHIER'],
                'status': Order.Status.PAID,
                'channel': Order.Channel.WHATSAPP,
                'paid_at': timezone.now() - timedelta(hours=2),
                'receipt_number': 'REC-DEMO-0002',
                'stock_deducted': True,
            },
        )
        if not paid.items.exists():
            OrderItem.objects.create(
                order=paid,
                product=product_map['PRN-EP-L3250'],
                description=product_map['PRN-EP-L3250'].name,
                quantity=1,
                unit_price=product_map['PRN-EP-L3250'].sale_price,
            )
            OrderItem.objects.create(
                order=paid,
                product=product_map['CAB-RJ45-5'],
                description=product_map['CAB-RJ45-5'].name,
                quantity=2,
                unit_price=product_map['CAB-RJ45-5'].sale_price,
            )
        paid.recalculate()
        if not paid.invoice_id:
            invoice = Invoice.objects.create(
                company=company,
                customer=rasoa,
                number='FAC-DEMO-0002',
                issue_date=date.today(),
                status='SENT',
                notes=paid.number,
            )
            for item in paid.items.all():
                InvoiceItem.objects.create(
                    invoice=invoice,
                    product=item.product,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
            invoice.recalculate()
            Payment.objects.create(
                company=company,
                invoice=invoice,
                amount=invoice.total,
                paid_at=timezone.now() - timedelta(hours=2),
                method='MVOLA',
                reference='MVOLA-DEMO-01',
            )
            invoice.recalculate()
            paid.invoice = invoice
            paid.amount_paid = invoice.total
            paid.total = invoice.total
            paid.subtotal = invoice.subtotal
            paid.status = Order.Status.PAID
            paid.save()

        delivery, delivery_created = Delivery.objects.get_or_create(
            company=company,
            order=paid,
            defaults={
                'assigned_to': users['DELIVERY'],
                'status': Delivery.Status.ASSIGNED,
                'payment_mode': Delivery.PaymentMode.PREPAID,
                'collection_status': Delivery.CollectionStatus.NONE,
                'recipient_name': rasoa.display_name,
                'recipient_phone': rasoa.phone,
                'address': 'Lot II M 45, quartier Andrainjato',
                'city': 'Fianarantsoa',
                'landmark': 'Près de l’université',
                'instructions': 'Appeler 10 minutes avant l’arrivée.',
                'assigned_at': timezone.now(),
            },
        )
        if delivery_created or not delivery.confirmation_code:
            delivery.generate_confirmation_code()
            delivery.save()
        DeliveryEvent.objects.get_or_create(
            company=company,
            delivery=delivery,
            event_type='ASSIGNED',
            defaults={
                'label': 'Livreur affecté',
                'notes': users['DELIVERY'].get_full_name(),
                'created_by': users['AGENT'],
            },
        )
        Notification.objects.get_or_create(
            company=company,
            recipient=users['DELIVERY'],
            kind='DELIVERY',
            target_id=delivery.id,
            defaults={
                'title': 'Nouvelle livraison affectée',
                'message': f'{paid.number} · Fianarantsoa',
                'target_path': f'/delivery?delivery={delivery.id}',
            },
        )

        Task.objects.get_or_create(
            company=company,
            title='Répondre aux messages clients non lus',
            defaults={
                'assigned_to': users['AGENT'],
                'priority': 'HIGH',
                'due_at': timezone.now() + timedelta(hours=2),
            },
        )
        conversation, _ = Conversation.objects.get_or_create(
            company=company,
            channel='WHATSAPP',
            customer=rasoa,
            defaults={
                'title': 'WhatsApp — Rasoa Marie',
                'language': 'mg',
                'assigned_to': users['AGENT'],
                'last_message_at': timezone.now(),
            },
        )
        conversation.assigned_to = users['AGENT']
        conversation.save(update_fields=['assigned_to', 'updated_at'])
        if not conversation.messages.exists():
            Message.objects.create(
                company=company,
                conversation=conversation,
                direction='IN',
                sender_name='Rasoa Marie',
                body='Salama, mbola misy ve ilay imprimante Epson L3250?',
                language='mg',
            )

        messenger_customer, _ = Customer.objects.get_or_create(
            company=company,
            code='ME-DEMO-CLIENT',
            defaults={
                'first_name': '',
                'last_name': '',
                'phone': '',
                'preferred_language': 'fr',
                'assigned_to': users['AGENT'],
            },
        )
        messenger, _ = Conversation.objects.get_or_create(
            company=company,
            channel='MESSENGER',
            customer=messenger_customer,
            defaults={
                'title': 'Messenger — Client sans identité',
                'language': 'fr',
                'assigned_to': users['AGENT'],
                'mode': 'AUTOMATIC',
                'ai_enabled': True,
                'last_intent': 'CONFIRM_ORDER',
                'last_message_at': timezone.now() - timedelta(minutes=8),
            },
        )
        messenger.assigned_to = users['AGENT']
        messenger.mode = 'AUTOMATIC'
        messenger.ai_enabled = True
        messenger.save(update_fields=['assigned_to', 'mode', 'ai_enabled', 'updated_at'])
        if not messenger.messages.exists():
            Message.objects.create(
                company=company,
                conversation=messenger,
                direction='IN',
                sender_name='Client Messenger',
                body='Le Asus Vivobook 15 est un peu cher, quel est votre meilleur conseil pour mon budget ?',
                language='fr',
                intent='NEGOTIATION',
            )
            Message.objects.create(
                company=company,
                conversation=messenger,
                direction='OUT',
                sender_name='SmartBiz AI',
                body='Je comprends votre budget. Le Vivobook 15 reste intéressant grâce à sa garantie et son coût d’usage. Je peux aussi comparer un Acer Aspire 5. Souhaitez-vous réserver le Vivobook ?',
                language='fr',
                intent='NEGOTIATION',
                is_ai_generated=True,
            )
            Message.objects.create(
                company=company,
                conversation=messenger,
                direction='IN',
                sender_name='Client Messenger',
                body='D’accord, je confirme le Asus Vivobook 15.',
                language='fr',
                intent='CONFIRM_ORDER',
            )
            Message.objects.create(
                company=company,
                conversation=messenger,
                direction='OUT',
                sender_name='SmartBiz AI',
                body='Votre confirmation est enregistrée. Un agent vérifie maintenant votre commande.',
                language='fr',
                intent='CONFIRM_ORDER',
                is_ai_generated=True,
            )

        ai_order, ai_order_created = Order.objects.get_or_create(
            company=company,
            number='CMD-AI-DEMO-0003',
            defaults={
                'customer': messenger_customer,
                'agent': users['AGENT'],
                'source_conversation': messenger,
                'status': Order.Status.DRAFT,
                'channel': Order.Channel.MESSENGER,
                'delivery_mode': 'À CONFIRMER',
                'ai_generated': True,
                'ai_confirmed': True,
                'ai_summary': 'Le client a négocié puis confirmé un Asus Vivobook 15 via Messenger.',
            },
        )
        if ai_order_created:
            ai_order.ai_generated = True
            ai_order.ai_confirmed = True
            ai_order.status = Order.Status.DRAFT
            ai_order.save()
        elif not ai_order.source_conversation_id:
            ai_order.source_conversation = messenger
            ai_order.save(update_fields=['source_conversation', 'updated_at'])
        if not ai_order.items.exists():
            OrderItem.objects.create(
                order=ai_order,
                product=product_map['LAP-ASUS-V15'],
                description=product_map['LAP-ASUS-V15'].name,
                quantity=1,
                unit_price=product_map['LAP-ASUS-V15'].sale_price,
            )
        ai_order.recalculate()
        Notification.objects.get_or_create(
            company=company,
            recipient=users['AGENT'],
            kind='AI_ORDER',
            target_id=ai_order.id,
            defaults={
                'title': 'Commande confirmée par le client',
                'message': f'L’IA a préparé {ai_order.number}. Vérifiez-la avant de l’envoyer à la caisse.',
                'target_path': f'/orders?order={ai_order.id}',
            },
        )

        Expense.objects.get_or_create(
            company=company,
            description='Transport approvisionnement',
            defaults={
                'category': 'Logistique',
                'amount': Decimal('180000'),
                'expense_date': date.today(),
                'method': 'CASH',
            },
        )
        AutomationRule.objects.get_or_create(
            company=company,
            name='Alerte commande non encaissée',
            defaults={
                'trigger': 'MANUAL',
                'actions': [
                    {'type': 'CREATE_TASK', 'title': 'Vérifier une commande en attente', 'priority': 'HIGH'},
                    {'type': 'NOTIFY', 'message': 'Une commande attend son paiement.'},
                ],
            },
        )

        self.stdout.write(self.style.SUCCESS('Données de démonstration à 4 rôles prêtes.'))

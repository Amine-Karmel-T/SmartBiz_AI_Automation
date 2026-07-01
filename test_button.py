import os


def main():
    import django
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()

    from accounts.models import User, Company
    from commerce.models import Order, OrderItem, Product
    from crm.models import Customer
    from commerce.services import prepare_order_for_payment
    from django.utils import timezone

    try:
        # Get company
        company = Company.objects.first()
        if not company:
            print("✗ No company found")
            return 1

        # Get agent
        agent = User.objects.filter(company=company, role='AGENT').first()
        if not agent:
            print("✗ No agent found")
            return 1

        print(f"✓ Found agent: {agent.username}")

        # Get customer
        customer = Customer.objects.filter(company=company).first()
        if not customer:
            customer, _ = Customer.objects.get_or_create(
                company=company,
                code='TEST-CUST',
                defaults={'name': 'Test', 'preferred_language': 'fr'}
            )

        # Get product
        product = Product.objects.filter(company=company).first()
        if not product:
            product, _ = Product.objects.get_or_create(
                company=company,
                sku='TEST-PROD',
                defaults={'name': 'Test Product', 'sale_price': 50000, 'stock': 100}
            )

        # Create order
        order = Order.objects.create(
            company=company,
            number=f'CMD-{timezone.now().timestamp():.0f}',
            customer=customer,
            agent=agent,
            status='DRAFT',
        )

        OrderItem.objects.create(
            order=order,
            product=product,
            description=product.name,
            quantity=1,
            unit_price=product.sale_price,
        )

        print(f"✓ Created order {order.number}")

        # Test send_to_cashier function
        print("Testing prepare_order_for_payment...")
        result = prepare_order_for_payment(order=order, actor=agent, notify_cashiers=False)
        print(f"✓ SUCCESS! Order status: {result.status}")
        print(f"✓ Invoice created: {result.invoice.number}")
        return 0

    except Exception as e:
        print(f"✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

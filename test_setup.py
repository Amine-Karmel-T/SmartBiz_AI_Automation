import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from accounts.models import User, Company
from commerce.models import Order, OrderItem, Product
from crm.models import Customer
from django.utils import timezone


def create_test_data():
    """Create lightweight test data when invoked explicitly.

    This function avoids accessing the database during module import so that
    test discovery doesn't fail. Run this file directly to populate demo data:

        python test_setup.py
    """
    # Create a test company
    company, _ = Company.objects.get_or_create(
        name='Test Company',
        defaults={'timezone': 'Africa/Johannesburg'}
    )

    # Create test users
    agent, _ = User.objects.get_or_create(
        username='test_agent',
        company=company,
        defaults={'role': 'AGENT', 'email': 'agent@test.com'}
    )

    cashier, _ = User.objects.get_or_create(
        username='test_cashier',
        company=company,
        defaults={'role': 'CASHIER', 'email': 'cashier@test.com'}
    )

    # Create customer
    customer, _ = Customer.objects.get_or_create(
        company=company,
        code='TEST-CUSTOMER',
        defaults={'name': 'Test Customer', 'preferred_language': 'fr'}
    )

    # Create a product
    product, _ = Product.objects.get_or_create(
        company=company,
        code='TEST-PRODUCT',
        defaults={
            'name': 'Test Product',
            'price': 50000,
            'unit': 'pcs',
            'stock': 100,
        }
    )

    # Create a test order
    order = Order.objects.create(
        company=company,
        number=f'CMD-{timezone.now().strftime("%Y%m%d%H%M%S")}',
        customer=customer,
        agent=agent,
        status='DRAFT',
    )

    # Add item to order
    OrderItem.objects.create(
        order=order,
        product=product,
        description=product.name,
        quantity=2,
        unit_price=product.price,
    )

    print(f"✓ Test order created: {order.id} ({order.number})")
    print(f"✓ Total: {order.total} Ar")
    print(f"✓ Ready to send to cashier")


if __name__ == '__main__':
    # Configure Django only when executing the script directly.
    import os
    import django

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()
    create_test_data()

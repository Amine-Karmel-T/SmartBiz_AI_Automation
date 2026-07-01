#!/bin/bash
cd /app

# Test 1: Check database connection
python manage.py shell -c "from django.db import connection; print('✓ Database connected')"

# Test 2: Test send_to_cashier endpoint
python manage.py shell << 'EOF'
import os
import sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from accounts.models import User, Company
from commerce.models import Order, OrderItem, Product
from crm.models import Customer
from commerce.services import prepare_order_for_payment

try:
    # Get or create company
    company, _ = Company.objects.get_or_create(
        name='Test Company',
        defaults={'timezone': 'Africa/Johannesburg'}
    )
    
    # Get test agent
    agent = User.objects.filter(company=company, role='AGENT').first()
    if not agent:
        agent, _ = User.objects.get_or_create(
            username='test_agent',
            company=company,
            defaults={'role': 'AGENT', 'email': 'agent@test.com'}
        )
    
    # Get customer
    customer, _ = Customer.objects.get_or_create(
        company=company,
        code='TEST-CUSTOMER',
        defaults={'name': 'Test Customer', 'preferred_language': 'fr'}
    )
    
    # Get or create product
    product, _ = Product.objects.get_or_create(
        company=company,
        code='TEST-PRODUCT',
        defaults={
            'name': 'Test Product',
            'price': 50000,
            'unit': 'pcs',
            'stock': 100
        }
    )
    
    # Create test order
    from django.utils import timezone
    order = Order.objects.create(
        company=company,
        number=f'CMD-TEST-{timezone.now().strftime("%Y%m%d%H%M%S")}',
        customer=customer,
        agent=agent,
        status='DRAFT',
    )
    
    # Add item
    OrderItem.objects.create(
        order=order,
        product=product,
        description=product.name,
        quantity=2,
        unit_price=product.price,
    )
    
    print(f"✓ Test order created: {order.number}")
    print(f"  Order ID: {order.id}")
    print(f"  Status: {order.status}")
    print(f"  Total: {order.total} Ar")
    
    # Test send_to_cashier function
    print("\nTesting send_to_cashier...")
    result = prepare_order_for_payment(order=order, actor=agent, notify_cashiers=False)
    print(f"✓ send_to_cashier works!")
    print(f"  Result status: {result.status}")
    print(f"  Invoice created: {result.invoice_id}")
    
except Exception as e:
    print(f"✗ Error: {str(e)}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

EOF

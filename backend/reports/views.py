from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from commerce.models import Expense, Order, OrderItem, Payment, Product
from communications.models import Conversation
from core.permissions import IsManager
from crm.models import Customer
from operations.models import Notification, Task
from deliveries.models import Delivery, CashRemittance


@extend_schema(
    responses=inline_serializer(
        name='DashboardResponse',
        fields={
            'role': serializers.CharField(),
            'currency': serializers.CharField(),
            'today_revenue': serializers.DecimalField(max_digits=14, decimal_places=0),
        },
    )
)
@api_view(['GET'])
def dashboard(request):
    company = request.user.company
    role = request.user.role
    today = timezone.localdate()
    start = timezone.make_aware(datetime.combine(today - timedelta(days=6), time.min))

    orders = Order.objects.filter(company=company)
    paid_orders = orders.filter(status__in=['PAID', 'READY', 'DELIVERED'])
    today_paid = paid_orders.filter(paid_at__date=today)
    today_revenue = today_paid.aggregate(value=Sum('amount_paid'))['value'] or Decimal('0')

    base = {'role': role, 'currency': 'MGA', 'today_revenue': today_revenue}

    if role == 'AGENT':
        my_orders = orders.filter(agent=request.user)
        base.update(
            {
                'unread_messages': Notification.objects.filter(
                    company=company, recipient=request.user, is_read=False, kind='MESSAGE'
                ).count(),
                'ai_orders': my_orders.filter(ai_generated=True, status='DRAFT').count(),
                'orders_today': my_orders.filter(created_at__date=today).count(),
                'pending_cashier': my_orders.filter(
                    status__in=['AWAITING_PAYMENT', 'PUSH_PENDING', 'PARTIAL']
                ).count(),
                'paid_today': my_orders.filter(status='PAID', paid_at__date=today).count(),
                'recent_orders': list(
                    my_orders.select_related('customer').values(
                        'id', 'number', 'status', 'total', 'channel', 'created_at', 'ai_generated'
                    )[:6]
                ),
                'popular_products': list(
                    Product.objects.filter(company=company, is_active=True)
                    .order_by('-stock')
                    .values('id', 'name', 'category', 'sale_price', 'stock', 'image_key')[:6]
                ),
            }
        )
        return Response(base)

    if role == 'DELIVERY':
        deliveries = Delivery.objects.filter(company=company, assigned_to=request.user)
        active = deliveries.exclude(status__in=['DELIVERED', 'CANCELLED'])
        collected = CashRemittance.objects.filter(
            company=company, courier=request.user, status__in=['PENDING', 'REMITTED']
        ).aggregate(value=Sum('amount'))['value'] or Decimal('0')
        base.update(
            {
                'active_deliveries': active.count(),
                'assigned_today': deliveries.filter(created_at__date=today).count(),
                'delivered_today': deliveries.filter(status='DELIVERED', delivered_at__date=today).count(),
                'cash_to_remit': collected,
                'recent_deliveries': list(
                    deliveries.select_related('order').values(
                        'id', 'order__number', 'status', 'recipient_name', 'city',
                        'payment_mode', 'amount_to_collect', 'created_at'
                    )[:7]
                ),
            }
        )
        return Response(base)

    if role == 'CASHIER':
        payments_today = Payment.objects.filter(company=company, paid_at__date=today)
        base.update(
            {
                'queue_count': orders.filter(
                    status__in=['AWAITING_PAYMENT', 'PUSH_PENDING', 'PARTIAL']
                ).count(),
                'push_pending': orders.filter(status='PUSH_PENDING').count(),
                'transactions_today': payments_today.count(),
                'partial_orders': orders.filter(status='PARTIAL').count(),
                'cash_total': payments_today.filter(method='CASH').aggregate(value=Sum('amount'))['value'] or 0,
                'mobile_total': payments_today.filter(
                    method__in=['MVOLA', 'ORANGE_MONEY', 'AIRTEL_MONEY']
                ).aggregate(value=Sum('amount'))['value'] or 0,
                'recent_transactions': list(
                    Payment.objects.filter(company=company)
                    .select_related('invoice')
                    .order_by('-paid_at')
                    .values('id', 'invoice__number', 'amount', 'method', 'paid_at')[:7]
                ),
            }
        )
        return Response(base)

    expenses = Expense.objects.filter(company=company).aggregate(value=Sum('amount'))['value'] or Decimal('0')
    revenue = Payment.objects.filter(company=company).aggregate(value=Sum('amount'))['value'] or Decimal('0')
    cogs_expr = ExpressionWrapper(
        F('quantity') * F('product__purchase_price'),
        output_field=DecimalField(max_digits=18, decimal_places=0),
    )
    cogs = OrderItem.objects.filter(
        order__company=company, order__status__in=['PAID', 'READY', 'DELIVERED']
    ).aggregate(value=Coalesce(Sum(cogs_expr), Decimal('0')))['value'] or Decimal('0')
    daily_sales = list(
        paid_orders.filter(paid_at__gte=start)
        .annotate(day=TruncDate('paid_at'))
        .values('day')
        .annotate(amount=Sum('amount_paid'), orders=Count('id'))
        .order_by('day')
    )
    inventory_value_expr = ExpressionWrapper(
        F('stock') * F('purchase_price'),
        output_field=DecimalField(max_digits=20, decimal_places=0),
    )
    inventory_value = Product.objects.filter(
        company=company, product_type='PRODUCT'
    ).aggregate(value=Coalesce(Sum(inventory_value_expr), Decimal('0')))['value'] or Decimal('0')
    base.update(
        {
            'orders_today': orders.filter(created_at__date=today).count(),
            'orders_pending': orders.filter(
                status__in=['AWAITING_PAYMENT', 'PUSH_PENDING', 'PARTIAL']
            ).count(),
            'revenue': revenue,
            'expenses': expenses,
            'cogs': cogs,
            'gross_margin': revenue - cogs,
            'estimated_profit': revenue - cogs - expenses,
            'inventory_value': inventory_value,
            'outstanding': sum((order.balance for order in orders.exclude(status='CANCELLED')), Decimal('0')),
            'customers': Customer.objects.filter(company=company, is_active=True).count(),
            'low_stock': Product.objects.filter(
                company=company, product_type='PRODUCT', stock__lte=F('low_stock_threshold')
            ).count(),
            'open_conversations': Conversation.objects.filter(company=company, status='OPEN').count(),
            'open_tasks': Task.objects.filter(company=company).exclude(status__in=['DONE', 'CANCELLED']).count(),
            'daily_sales': daily_sales,
            'category_stock': list(
                Product.objects.filter(company=company, product_type='PRODUCT')
                .values('category')
                .annotate(items=Count('id'), stock=Sum('stock'))
                .order_by('-items')[:7]
            ),
            'recent_orders': list(
                orders.select_related('customer', 'agent', 'cashier').values(
                    'id',
                    'number',
                    'status',
                    'total',
                    'channel',
                    'agent__first_name',
                    'cashier__first_name',
                    'created_at',
                )[:7]
            ),
        }
    )
    return Response(base)


@api_view(['GET'])
@permission_classes([IsManager])
def financial_report(request):
    company = request.user.company
    payments = Payment.objects.filter(company=company)
    expenses = Expense.objects.filter(company=company)
    paid_orders = Order.objects.filter(company=company, status__in=['PAID', 'READY', 'DELIVERED'])

    revenue = payments.aggregate(value=Sum('amount'))['value'] or Decimal('0')
    expense_total = expenses.aggregate(value=Sum('amount'))['value'] or Decimal('0')
    cogs_expr = ExpressionWrapper(
        F('quantity') * F('product__purchase_price'),
        output_field=DecimalField(max_digits=18, decimal_places=0),
    )
    cogs = OrderItem.objects.filter(order__in=paid_orders).aggregate(
        value=Coalesce(Sum(cogs_expr), Decimal('0'))
    )['value'] or Decimal('0')
    gross_margin = revenue - cogs
    net_result = gross_margin - expense_total

    monthly_revenue = list(
        payments.annotate(month=TruncMonth('paid_at'))
        .values('month')
        .annotate(amount=Sum('amount'))
        .order_by('month')
    )
    monthly_expenses = list(
        expenses.annotate(month=TruncMonth('expense_date'))
        .values('month')
        .annotate(amount=Sum('amount'))
        .order_by('month')
    )
    payment_methods = list(
        payments.values('method').annotate(amount=Sum('amount'), count=Count('id')).order_by('-amount')
    )
    inventory_expr = ExpressionWrapper(
        F('stock') * F('purchase_price'),
        output_field=DecimalField(max_digits=20, decimal_places=0),
    )
    inventory_value = Product.objects.filter(
        company=company, product_type='PRODUCT'
    ).aggregate(value=Coalesce(Sum(inventory_expr), Decimal('0')))['value'] or Decimal('0')
    outstanding = sum(
        (order.balance for order in Order.objects.filter(company=company).exclude(status='CANCELLED')),
        Decimal('0'),
    )

    return Response(
        {
            'currency': 'MGA',
            'revenue': revenue,
            'cogs': cogs,
            'gross_margin': gross_margin,
            'expenses': expense_total,
            'net_result': net_result,
            'inventory_value': inventory_value,
            'outstanding': outstanding,
            'paid_orders': paid_orders.count(),
            'monthly_revenue': monthly_revenue,
            'monthly_expenses': monthly_expenses,
            'payment_methods': payment_methods,
        }
    )

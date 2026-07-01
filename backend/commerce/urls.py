from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    CashClosureViewSet,
    ExpenseViewSet,
    InvoiceViewSet,
    OrderViewSet,
    PaymentPushRequestViewSet,
    PaymentViewSet,
    ProductViewSet,
    QuotationViewSet,
    StockMovementViewSet,
    papi_payment_webhook,
)

router = DefaultRouter()
router.register('products', ProductViewSet)
router.register('stock-movements', StockMovementViewSet)
router.register('quotations', QuotationViewSet)
router.register('orders', OrderViewSet)
router.register('invoices', InvoiceViewSet)
router.register('payments', PaymentViewSet)
router.register('payment-push-requests', PaymentPushRequestViewSet)
router.register('expenses', ExpenseViewSet)
router.register('cash-closures', CashClosureViewSet)

urlpatterns = router.urls + [path('payment-webhooks/papi/', papi_payment_webhook, name='papi-payment-webhook')]

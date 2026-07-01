from rest_framework.routers import DefaultRouter

from .views import CashRemittanceViewSet, DeliveryViewSet

router = DefaultRouter()
router.register('deliveries', DeliveryViewSet, basename='delivery')
router.register('cash-remittances', CashRemittanceViewSet, basename='cash-remittance')

urlpatterns = router.urls

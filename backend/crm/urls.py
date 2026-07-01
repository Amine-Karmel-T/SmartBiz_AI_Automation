from rest_framework.routers import DefaultRouter
from .views import CustomerViewSet,LeadViewSet,OpportunityViewSet
router=DefaultRouter(); router.register('customers',CustomerViewSet); router.register('leads',LeadViewSet); router.register('opportunities',OpportunityViewSet)
urlpatterns=router.urls

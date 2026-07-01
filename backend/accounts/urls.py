from rest_framework.routers import DefaultRouter
from .views import CompanyViewSet, UserViewSet
router=DefaultRouter(); router.register('companies',CompanyViewSet,'company'); router.register('users',UserViewSet,'user')
urlpatterns=router.urls

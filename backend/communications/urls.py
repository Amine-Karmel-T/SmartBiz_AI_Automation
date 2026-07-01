from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import ChannelIntegrationViewSet,ConversationViewSet,MessageViewSet,meta_webhook,simulate_webhook
router=DefaultRouter(); router.register('integrations',ChannelIntegrationViewSet); router.register('conversations',ConversationViewSet); router.register('messages',MessageViewSet)
urlpatterns=router.urls+[path('webhooks/simulate/',simulate_webhook),path('webhooks/<str:channel>/',meta_webhook)]

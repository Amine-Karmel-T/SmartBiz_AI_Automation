from rest_framework.decorators import action
from rest_framework.response import Response

from core.viewsets import TenantModelViewSet
from .models import Notification, Task
from .serializers import NotificationSerializer, TaskSerializer


class TaskViewSet(TenantModelViewSet):
    queryset = Task.objects.select_related('assigned_to', 'customer', 'opportunity').all()
    serializer_class = TaskSerializer
    search_fields = ['title', 'description']
    ordering_fields = ['due_at', 'priority', 'created_at']


class NotificationViewSet(TenantModelViewSet):
    queryset = Notification.objects.select_related('recipient').all()
    serializer_class = NotificationSerializer
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        return super().get_queryset().filter(recipient=self.request.user)

    @action(detail=False, methods=['get'], url_path='summary')
    def summary(self, request):
        queryset = self.get_queryset()
        unread = queryset.filter(is_read=False).count()
        items = NotificationSerializer(queryset[:12], many=True).data
        return Response({'unread': unread, 'results': items})

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read', 'updated_at'])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'ok': True})

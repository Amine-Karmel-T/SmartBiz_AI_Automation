from rest_framework import serializers
from .models import Notification, Task


class TaskSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(source='assigned_to.get_full_name', read_only=True)
    customer_name = serializers.CharField(source='customer.display_name', read_only=True)

    class Meta:
        model = Task
        exclude = ('company',)


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        exclude = ('company', 'recipient')
        read_only_fields = (
            'kind',
            'title',
            'message',
            'target_path',
            'target_id',
            'created_at',
            'updated_at',
        )

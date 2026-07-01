from rest_framework import serializers
from .models import AutomationRule
class AutomationRuleSerializer(serializers.ModelSerializer):
    class Meta: model=AutomationRule; exclude=('company',)

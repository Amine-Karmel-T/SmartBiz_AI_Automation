from rest_framework import serializers
from .models import Customer,Lead,Opportunity
class CustomerSerializer(serializers.ModelSerializer):
    display_name=serializers.CharField(read_only=True)
    class Meta: model=Customer; exclude=('company',)
class LeadSerializer(serializers.ModelSerializer):
    display_name=serializers.CharField(read_only=True)
    class Meta: model=Lead; exclude=('company',)
class OpportunitySerializer(serializers.ModelSerializer):
    customer_name=serializers.CharField(source='customer.display_name',read_only=True)
    class Meta: model=Opportunity; exclude=('company',)

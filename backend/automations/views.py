from rest_framework.decorators import action
from rest_framework.response import Response
from core.viewsets import TenantModelViewSet
from .models import AutomationRule
from .serializers import AutomationRuleSerializer
from .services import run_rule
class AutomationRuleViewSet(TenantModelViewSet):
    queryset=AutomationRule.objects.all(); serializer_class=AutomationRuleSerializer
    @action(detail=True,methods=['post'])
    def run(self,request,pk=None): return Response({'results':run_rule(self.get_object(),request.user)})

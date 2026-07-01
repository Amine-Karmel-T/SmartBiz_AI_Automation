from io import BytesIO
from openpyxl import Workbook
from django.http import HttpResponse
from rest_framework.decorators import action
from core.viewsets import TenantModelViewSet
from .models import Customer,Lead,Opportunity
from .serializers import CustomerSerializer,LeadSerializer,OpportunitySerializer

class CustomerViewSet(TenantModelViewSet):
    queryset=Customer.objects.select_related('assigned_to').all().order_by('id'); serializer_class=CustomerSerializer
    search_fields=['first_name','last_name','business_name','email','phone']; ordering_fields=['created_at','first_name','business_name']
    @action(detail=False,methods=['get'])
    def export_excel(self,request):
        wb=Workbook(); ws=wb.active; ws.title='Clients'; ws.append(['Code','Nom','Entreprise','Téléphone','E-mail','Ville','Langue'])
        for c in self.get_queryset().order_by('first_name'):
            ws.append([c.code,c.display_name,c.business_name,c.phone,c.email,c.city,c.preferred_language])
        stream=BytesIO(); wb.save(stream); stream.seek(0)
        resp=HttpResponse(stream.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        resp['Content-Disposition']='attachment; filename="clients.xlsx"'; return resp

class LeadViewSet(TenantModelViewSet):
    queryset=Lead.objects.select_related('assigned_to').all(); serializer_class=LeadSerializer
    search_fields=['first_name','last_name','business_name','email','phone','source']; ordering_fields=['created_at','score','estimated_value']

class OpportunityViewSet(TenantModelViewSet):
    queryset=Opportunity.objects.select_related('customer','lead','assigned_to').all(); serializer_class=OpportunitySerializer
    search_fields=['title','customer__first_name','customer__last_name']; ordering_fields=['created_at','amount','probability','expected_close']

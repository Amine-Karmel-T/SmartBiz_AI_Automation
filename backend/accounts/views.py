from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from core.permissions import IsCompanyAdmin, IsCompanyMember
from .models import Company, User
from .serializers import CompanySerializer, UserSerializer

class CompanyViewSet(viewsets.ModelViewSet):
    queryset=Company.objects.all()
    serializer_class=CompanySerializer
    permission_classes=[IsCompanyMember]
    def get_queryset(self):
        if self.request.user.is_superuser and not self.request.user.company_id: return Company.objects.all()
        return Company.objects.filter(id=self.request.user.company_id)

class UserViewSet(viewsets.ModelViewSet):
    queryset=User.objects.all()
    serializer_class=UserSerializer
    permission_classes=[IsCompanyAdmin]
    search_fields=['username','email','first_name','last_name']
    ordering_fields=['date_joined','first_name','role']
    def get_queryset(self):
        if self.request.user.is_superuser and not self.request.user.company_id: return User.objects.all()
        return User.objects.filter(company=self.request.user.company).order_by('id')
    def perform_create(self,serializer): serializer.save(company=self.request.user.company)
    @action(detail=False,methods=['get'],permission_classes=[IsCompanyMember])
    def me(self,request): return Response(UserSerializer(request.user).data)

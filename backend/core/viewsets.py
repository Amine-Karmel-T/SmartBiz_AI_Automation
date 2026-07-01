from rest_framework.viewsets import ModelViewSet
from .permissions import IsCompanyMember

class TenantModelViewSet(ModelViewSet):
    permission_classes=[IsCompanyMember]
    def get_queryset(self):
        qs=super().get_queryset()
        if self.request.user.is_superuser and not self.request.user.company_id:
            return qs
        return qs.filter(company=self.request.user.company)
    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)

from django.conf import settings
from django.db import models

class TimeStampedModel(models.Model):
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta: abstract=True

class TenantModel(TimeStampedModel):
    company=models.ForeignKey('accounts.Company',on_delete=models.CASCADE)
    class Meta: abstract=True

class AuditLog(TimeStampedModel):
    company=models.ForeignKey('accounts.Company',on_delete=models.CASCADE,null=True,blank=True)
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True)
    action=models.CharField(max_length=80)
    model_name=models.CharField(max_length=100,blank=True)
    object_id=models.CharField(max_length=64,blank=True)
    details=models.JSONField(default=dict,blank=True)
    ip_address=models.GenericIPAddressField(null=True,blank=True)
    def __str__(self): return f'{self.action} {self.model_name} {self.object_id}'

from django.db import models
from core.models import TenantModel
class AutomationRule(TenantModel):
    name=models.CharField(max_length=180)
    trigger=models.CharField(max_length=50,choices=[('NEW_LEAD','Nouveau prospect'),('INVOICE_OVERDUE','Facture en retard'),('LOW_STOCK','Stock faible'),('MANUAL','Manuel')],default='MANUAL')
    conditions=models.JSONField(default=dict,blank=True)
    actions=models.JSONField(default=list,blank=True)
    is_active=models.BooleanField(default=True)
    last_run_at=models.DateTimeField(null=True,blank=True)
    run_count=models.PositiveIntegerField(default=0)

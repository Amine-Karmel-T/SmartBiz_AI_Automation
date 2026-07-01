from celery import shared_task
from .models import AutomationRule
from .services import run_rule
@shared_task
def run_active_manual_rules():
    count=0
    for rule in AutomationRule.objects.filter(is_active=True,trigger='MANUAL'):
        run_rule(rule); count+=1
    return count

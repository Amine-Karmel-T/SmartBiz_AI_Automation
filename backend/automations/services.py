from django.utils import timezone
from operations.models import Task

def run_rule(rule,user=None):
    results=[]
    for action in rule.actions:
        if action.get('type')=='CREATE_TASK':
            task=Task.objects.create(company=rule.company,title=action.get('title',f'Automatisation : {rule.name}'),description=action.get('description',''),priority=action.get('priority','NORMAL'),assigned_to=user)
            results.append({'type':'CREATE_TASK','id':task.id})
        elif action.get('type')=='NOTIFY': results.append({'type':'NOTIFY','message':action.get('message','Notification créée')})
        else: results.append({'type':action.get('type','UNKNOWN'),'status':'simulated'})
    rule.last_run_at=timezone.now(); rule.run_count+=1; rule.save(update_fields=['last_run_at','run_count'])
    return results

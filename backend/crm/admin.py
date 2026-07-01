from django.contrib import admin
from .models import Customer,Lead,Opportunity
admin.site.register([Customer,Lead,Opportunity])

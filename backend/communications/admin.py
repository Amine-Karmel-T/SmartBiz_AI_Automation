from django.contrib import admin
from .models import ChannelIntegration,Conversation,Message
admin.site.register([ChannelIntegration,Conversation,Message])

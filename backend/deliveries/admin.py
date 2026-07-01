from django.contrib import admin

from .models import CashRemittance, Delivery, DeliveryEvent

admin.site.register(Delivery)
admin.site.register(DeliveryEvent)
admin.site.register(CashRemittance)

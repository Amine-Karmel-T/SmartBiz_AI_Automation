from django.urls import path
from .views import dashboard, financial_report

urlpatterns = [
    path('dashboard/', dashboard),
    path('financial/', financial_report),
]

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from django.http import JsonResponse


def health(request):
    return JsonResponse({"status": "ok"})

urlpatterns=[
 path('api/health/',health,name='health'),
 path('admin/',admin.site.urls),
 path('api/auth/token/',TokenObtainPairView.as_view(),name='token_obtain_pair'),
 path('api/auth/refresh/',TokenRefreshView.as_view(),name='token_refresh'),
 path('api/schema/',SpectacularAPIView.as_view(),name='schema'),
 path('api/docs/',SpectacularSwaggerView.as_view(url_name='schema'),name='swagger-ui'),
 path('api/',include('accounts.urls')),
 path('api/crm/',include('crm.urls')),
 path('api/commerce/',include('commerce.urls')),
 path('api/operations/',include('operations.urls')),
 path('api/communications/',include('communications.urls')),
 path('api/automations/',include('automations.urls')),
 path('api/delivery/',include('deliveries.urls')),
 path('api/reports/',include('reports.urls')),
]
if settings.DEBUG:
 urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

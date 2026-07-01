from pathlib import Path
from datetime import timedelta
import os
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv('SECRET_KEY', 'dev-only-secret-key-change-this-before-production-64-chars-minimum')
DEBUG = os.getenv('DEBUG', '1') == '1'
ALLOWED_HOSTS = [x.strip() for x in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if x.strip()]

INSTALLED_APPS = [
    'django.contrib.admin','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions',
    'django.contrib.messages','django.contrib.staticfiles',
    'corsheaders','rest_framework','rest_framework_simplejwt','drf_spectacular',
    'core','accounts','crm','commerce','operations','communications','automations','deliveries','reports',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware','whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware','django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[],'APP_DIRS':True,
'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
WSGI_APPLICATION='config.wsgi.application'
ASGI_APPLICATION='config.asgi.application'

if os.getenv('DB_ENGINE','sqlite') == 'postgres':
    DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':os.getenv('DB_NAME','smartbiz'),
    'USER':os.getenv('DB_USER','smartbiz'),'PASSWORD':os.getenv('DB_PASSWORD','smartbiz_password'),
    'HOST':os.getenv('DB_HOST','db'),'PORT':os.getenv('DB_PORT','5432')}}
else:
    DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3'}}

AUTH_PASSWORD_VALIDATORS=[
 {'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
 {'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator'},
 {'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},
 {'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LANGUAGE_CODE='fr-fr'
TIME_ZONE='Indian/Antananarivo'
USE_I18N=True
USE_TZ=True
STATIC_URL='static/'
STATIC_ROOT=BASE_DIR/'staticfiles'
MEDIA_URL='/media/'
MEDIA_ROOT=BASE_DIR/'media'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
AUTH_USER_MODEL='accounts.User'

CORS_ALLOWED_ORIGINS=[x.strip() for x in os.getenv('CORS_ALLOWED_ORIGINS','http://localhost:5173,http://localhost:3000').split(',') if x.strip()]
CORS_ALLOW_CREDENTIALS=True
REST_FRAMEWORK={
 'DEFAULT_AUTHENTICATION_CLASSES':('rest_framework_simplejwt.authentication.JWTAuthentication',),
 'DEFAULT_PERMISSION_CLASSES':('rest_framework.permissions.IsAuthenticated',),
 'DEFAULT_PAGINATION_CLASS':'rest_framework.pagination.PageNumberPagination','PAGE_SIZE':25,
 'DEFAULT_SCHEMA_CLASS':'drf_spectacular.openapi.AutoSchema',
 'EXCEPTION_HANDLER':'core.exceptions.api_exception_handler',
 'DEFAULT_FILTER_BACKENDS':('rest_framework.filters.SearchFilter','rest_framework.filters.OrderingFilter'),
}
SIMPLE_JWT={'ACCESS_TOKEN_LIFETIME':timedelta(minutes=60),'REFRESH_TOKEN_LIFETIME':timedelta(days=7),'ROTATE_REFRESH_TOKENS':True,'BLACKLIST_AFTER_ROTATION':False}
SPECTACULAR_SETTINGS={'TITLE':'SmartBiz CRM/ERP API','DESCRIPTION':'API multi-entreprise pour PME, monnaie MGA, livraison et IA omnicanale.','VERSION':'5.2.0'}

CELERY_BROKER_URL=os.getenv('REDIS_URL','redis://localhost:6379/0')
CELERY_RESULT_BACKEND=CELERY_BROKER_URL
CELERY_TASK_ALWAYS_EAGER=os.getenv('CELERY_TASK_ALWAYS_EAGER','0')=='1'
META_VERIFY_TOKEN=os.getenv('META_VERIFY_TOKEN','smartbiz-meta-test-token')
ENABLE_DEMO_ENDPOINTS=os.getenv('ENABLE_DEMO_ENDPOINTS','1' if DEBUG else '0')=='1'

META_GRAPH_VERSION=os.getenv('META_GRAPH_VERSION','v25.0').strip()
META_GRAPH_BASE_URL=os.getenv('META_GRAPH_BASE_URL','https://graph.facebook.com').strip().rstrip('/')
META_HTTP_TIMEOUT_SECONDS=int(os.getenv('META_HTTP_TIMEOUT_SECONDS','25'))
META_DEFAULT_COMPANY_SLUG=os.getenv('META_DEFAULT_COMPANY_SLUG','demo-madagascar').strip()
META_APP_SECRET=os.getenv('META_APP_SECRET','').strip()
WHATSAPP_ACCESS_TOKEN=os.getenv('WHATSAPP_ACCESS_TOKEN','').strip()
WHATSAPP_PHONE_NUMBER_ID=os.getenv('WHATSAPP_PHONE_NUMBER_ID','').strip()
MESSENGER_PAGE_ACCESS_TOKEN=os.getenv('MESSENGER_PAGE_ACCESS_TOKEN','').strip()
MESSENGER_PAGE_ID=os.getenv('MESSENGER_PAGE_ID','').strip()
PUBLIC_APP_URL=os.getenv('PUBLIC_APP_URL','http://localhost:3000').strip().rstrip('/')
PAYMENT_PROVIDER=os.getenv('PAYMENT_PROVIDER','demo').strip()
PAYMENT_API_URL=os.getenv('PAYMENT_API_URL','https://app.papi.mg/dashboard/api/payment-links').strip()
PAYMENT_API_KEY=os.getenv('PAYMENT_API_KEY', os.getenv('PAPI_API_KEY','')).strip()
PAYMENT_TEST_MODE=os.getenv('PAYMENT_TEST_MODE','1')=='1'
AI_PROVIDER=os.getenv('AI_PROVIDER','mock').strip()
AI_API_KEY=os.getenv('AI_API_KEY','').strip()
AI_BASE_URL=os.getenv('AI_BASE_URL','').strip().rstrip('/')
AI_MODEL=os.getenv('AI_MODEL','').strip()
AI_TIMEOUT_SECONDS=int(os.getenv('AI_TIMEOUT_SECONDS','20'))
AI_AUTO_PREPARE_PAYMENT=os.getenv('AI_AUTO_PREPARE_PAYMENT','1')=='1'
PAYMENT_PUSH_MODE=os.getenv('PAYMENT_PUSH_MODE','demo')
PAYMENT_WEBHOOK_SECRET=os.getenv('PAYMENT_WEBHOOK_SECRET','change-this-payment-webhook-secret')
DEFAULT_CURRENCY='MGA'
EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend'
SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https')

if 'test' in sys.argv:
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
    CELERY_TASK_ALWAYS_EAGER = True

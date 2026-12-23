"""Django settings for keel.docklabs.ai — the Keel admin console.

Reads configuration from environment variables (Railway sets these automatically).
"""
import os
import secrets
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1', 'yes')

SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-dev-only-' + secrets.token_urlsafe(32)
    else:
        raise ImproperlyConfigured(
            'SECRET_KEY env var is required in production (DEBUG=False).'
        )

_default_hosts = 'localhost,127.0.0.1' if DEBUG else ''
ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get('ALLOWED_HOSTS', _default_hosts).split(',') if h.strip()
]
if not DEBUG and not ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        'ALLOWED_HOSTS env var is required in production (DEBUG=False).'
    )
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', 'https://keel.docklabs.ai').split(',')
]

# ---------------------------------------------------------------------------
# Apps
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.humanize',  # filters used by keel/components/ templates (naturaltime, filesizeformat-via-humanize)
    # Third party
    'oauth2_provider',  # Phase 2b: Keel as OIDC IdP
    # Keel modules
    'keel.accounts',
    'keel.requests',
    'keel.notifications',
    'keel.core',
    'keel.security',
    'keel.geo',
    'keel.periods',
    'keel.reporting',
    'keel.compliance',
    'keel.calendar',
    'keel.scheduling',
    'keel.signatures',
    'keel.foia',  # FOIA export registry + foia_audit command (abstract models only, no migrations)
    'keel.mentions',  # suite-wide @-mentions on notes (0.42.0)
    'keel.ai.apps.KeelAIConfig',  # /api/v1/ai/key/ — user AI key handoff
    'keel.settings.apps.KeelSettingsConfig',  # /settings/ panel framework
    'keel.oidc.apps.KeelOIDCConfig',  # Phase 2b: OIDC validator + claims
    # keel_site local apps
    'keel_site.audit.apps.AuditConfig',  # /audit/ cross-product audit log
    'keel_site.ops.apps.OpsConfig',      # /ops/ cross-product operational console
]

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'keel.security.middleware.SecurityHeadersMiddleware',
    'keel.security.middleware.FailedLoginMonitor',
    'keel_site.middleware.APICorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'keel.accounts.middleware.ProductAccessMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'keel.core.middleware.AuditMiddleware',
]

ROOT_URLCONF = 'keel_site.urls'

# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'keel_site' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'keel.core.context_processors.site_context',
                'keel.core.context_processors.fleet_context',
                'keel.core.context_processors.breadcrumb_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'keel_site.wsgi.application'

# ---------------------------------------------------------------------------
# Database — Railway provides DATABASE_URL automatically
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get('DATABASE_URL', f'sqlite:///{BASE_DIR / "db.sqlite3"}')

DATABASES = {
    'default': dj_database_url.parse(DATABASE_URL),
    # Keel admin console is the primary user of the shared DB,
    # so keel DB = default DB here. The router is still listed so
    # that products installing keel as a library can override with
    # a separate keel database.
    'keel': dj_database_url.parse(DATABASE_URL),
}

# When default and keel point to the same database (single-DB deployment),
# skip the router so Django can migrate all tables to one DB without conflict.
# Products with a separate keel DB will add the router in their own settings.
DATABASE_ROUTERS = []

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = 'keel_accounts.KeelUser'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'

# The shared LoginForm accepts either a username or an email — wire the
# backend that honors that contract. Without this, Django's default
# ModelBackend only matches the username column and email logins silently
# fail with "Please enter a correct username and password".
AUTHENTICATION_BACKENDS = [
    'keel.accounts.backends.UsernameOrEmailBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# Where invitees land after accepting their invitation. keel.docklabs.ai
# is the identity console — most invitees won't have admin rights here,
# so we send them to Helm (the suite home dashboard) instead. Override
# via env var if a deployment wants a different post-accept landing.
KEEL_INVITATION_LANDING_URL = os.environ.get(
    'KEEL_INVITATION_LANDING_URL',
    'https://helm.docklabs.ai/dashboard/',
)

# Email — console in dev, SMTP in production
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend',
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.migadu.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1')
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', 'False').lower() in ('true', '1')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@docklabs.ai')
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
EMAIL_TIMEOUT = 10  # seconds — prevent SMTP hangs from blocking notification threads
PASSWORD_RESET_TIMEOUT = 259200  # 3 days in seconds

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Minimum password length (match all DockLabs products)
AUTH_PASSWORD_VALIDATORS[1]['OPTIONS'] = {'min_length': 10}

# ---------------------------------------------------------------------------
# OIDC Identity Provider (Phase 2b)
# ---------------------------------------------------------------------------
# Keel acts as the OAuth2/OIDC provider for the entire DockLabs suite.
# Each product is a confidential client that authenticates by redirecting
# users here. The signing key is required in production; in dev a temporary
# key is generated on first run if KEEL_OIDC_PRIVATE_KEY is not set.
#
# To generate a signing key (one-time, run locally):
#   openssl genrsa -out keel_oidc_key.pem 2048
#   cat keel_oidc_key.pem  # paste into Railway env var KEEL_OIDC_PRIVATE_KEY

KEEL_OIDC_PRIVATE_KEY = os.environ.get('KEEL_OIDC_PRIVATE_KEY', '')

if not KEEL_OIDC_PRIVATE_KEY and DEBUG:
    # Auto-generate an ephemeral key for local development. NEVER do this
    # in production — every restart would invalidate previously issued tokens.
    try:
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization
        _key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        KEEL_OIDC_PRIVATE_KEY = _key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()
    except ImportError:
        pass  # cryptography not installed; OIDC will be unavailable in dev

OAUTH2_PROVIDER = {
    'OIDC_ENABLED': True,
    'OIDC_RSA_PRIVATE_KEY': KEEL_OIDC_PRIVATE_KEY,
    'OIDC_ISS_ENDPOINT': os.environ.get('KEEL_OIDC_ISSUER', 'https://keel.docklabs.ai'),
    'PKCE_REQUIRED': True,
    'OAUTH2_VALIDATOR_CLASS': 'keel.oidc.validators.KeelOIDCValidator',
    'SCOPES': {
        'openid': 'OpenID Connect',
        'profile': 'User profile',
        'email': 'Email address',
        'product_access': 'DockLabs per-product role assignments',
        # Organization claims (org slug + name) ride on a separate
        # scope so products that don't need them aren't forced to
        # accept org-level data in their tokens.
        'organization': 'DockLabs customer organization',
        # AI gating claims (ai_enabled_products + ai_key_present).
        # Products that want AI gating must add ``'ai'`` to their
        # SOCIALACCOUNT_PROVIDERS APP scope list — otherwise the
        # claims are silently scrubbed by oidc_claim_scope filtering
        # (same trap as ``product_access`` and ``organization``).
        'ai': 'DockLabs AI feature gating',
        # Helm's MCP connector (a remote MCP server Claude connects to).
        # Granted only through an interactive consent screen to the
        # public client created by ``register_mcp_client``. Helm requires
        # this scope AND an RFC 8707 audience of its /mcp endpoint.
        'helm.tasks': 'Read and complete your Helm tasks',
    },
    # DEFAULT_SCOPES intentionally does NOT include 'organization' —
    # only products that have explicitly added it to their
    # SOCIALACCOUNT_PROVIDERS APP scope list will receive the claim.
    # Adding it here would force every existing product to accept the
    # new claim on the next token refresh without a code change.
    'DEFAULT_SCOPES': ['openid', 'profile', 'email', 'product_access'],
    # 1 hour access tokens, 14 day refresh tokens
    'ACCESS_TOKEN_EXPIRE_SECONDS': 3600,
    'REFRESH_TOKEN_EXPIRE_SECONDS': 14 * 24 * 3600,
    'ROTATE_REFRESH_TOKEN': True,
    # MCP authorization (RFC 8414 metadata at the origin root, see
    # keel_site/urls.py). MCP clients such as Claude are PUBLIC clients:
    # PKCE, no client secret. Advertise ``none`` so they can tell, and
    # stop accepting/advertising the ``plain`` PKCE method (RFC 9700
    # 2.1.1) -- every suite product already sends S256 via allauth.
    'OAUTH2_TOKEN_ENDPOINT_AUTH_METHODS_SUPPORTED': [
        'client_secret_post', 'client_secret_basic', 'none',
    ],
    'OIDC_TOKEN_ENDPOINT_AUTH_METHODS_SUPPORTED': [
        'client_secret_post', 'client_secret_basic', 'none',
    ],
    'COMPLIANT_BCP_RFC9700_PKCE_METHOD': True,
    # RP-initiated logout (OIDC end_session_endpoint) so that clicking
    # "log out" on any product also kills the Keel IdP session. Without
    # this, a user who logs out of harbor and then clicks "Sign in with
    # DockLabs" is silently re-authed from the still-active Keel cookie.
    'OIDC_RP_INITIATED_LOGOUT_ENABLED': True,
    # Skip the "are you sure?" confirmation page — the click-through
    # friction defeats the purpose of chaining logouts across the suite.
    'OIDC_RP_INITIATED_LOGOUT_ALWAYS_PROMPT': False,
    # STRICT validation: django-oauth-toolkit checks the requested
    # post_logout_redirect_uri against each Application's registered
    # ``post_logout_redirect_uris`` list. An unregistered URI is rejected
    # before the logout completes. This closes the open-redirect path
    # that would otherwise let an attacker bounce an authenticated user
    # to an arbitrary external URL after logout.
    'OIDC_RP_INITIATED_LOGOUT_STRICT_REDIRECT_URIS': True,
}

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/New_York'
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files — WhiteNoise serves them in production
# ---------------------------------------------------------------------------
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = []

STORAGES = {
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# ---------------------------------------------------------------------------
# Keel configuration
# ---------------------------------------------------------------------------
KEEL_PRODUCT_NAME = 'Keel'
KEEL_PRODUCT_CODE = 'keel'
KEEL_PRODUCT_ICON = 'bi-gear-wide-connected'
KEEL_PRODUCT_SUBTITLE = 'DockLabs Admin Console'
KEEL_FLEET_PRODUCTS = [
    {'name': 'Helm', 'label': 'Helm', 'code': 'helm', 'url': 'https://helm.docklabs.ai/dashboard/', 'icon': 'bi-compass'},
    {'name': 'Harbor', 'label': 'Harbor', 'code': 'harbor', 'url': 'https://harbor.docklabs.ai/dashboard/', 'icon': 'bi-bank2'},
    {'name': 'Beacon', 'label': 'Beacon', 'code': 'beacon', 'url': 'https://beacon.docklabs.ai/dashboard/', 'icon': 'bi-broadcast'},
    {'name': 'Bounty', 'label': 'Bounty', 'code': 'bounty', 'url': 'https://bounty.docklabs.ai/dashboard/', 'icon': 'bi-globe'},
    {'name': 'Lookout', 'label': 'Lookout', 'code': 'lookout', 'url': 'https://lookout.docklabs.ai/dashboard/', 'icon': 'bi-binoculars'},
    {'name': 'Admiralty', 'label': 'Admiralty', 'code': 'admiralty', 'url': 'https://admiralty.docklabs.ai/dashboard/', 'icon': 'bi-shield-check'},
    {'name': 'Manifest', 'label': 'Manifest', 'code': 'manifest', 'url': 'https://manifest.docklabs.ai/dashboard/', 'icon': 'bi-pen'},
    {'name': 'Purser', 'label': 'Purser', 'code': 'purser', 'url': 'https://purser.docklabs.ai/dashboard/', 'icon': 'bi-safe2'},
    {'name': 'Yeoman', 'label': 'Yeoman', 'code': 'yeoman', 'url': 'https://yeoman.docklabs.ai/dashboard/', 'icon': 'bi-calendar-event'},
]
KEEL_GATE_ACCESS = False  # Keel admin console doesn't gate itself

# Notification system — point to concrete models in keel_accounts
KEEL_NOTIFICATION_MODEL = 'keel_accounts.Notification'
KEEL_NOTIFICATION_PREFERENCE_MODEL = 'keel_accounts.NotificationPreference'
KEEL_NOTIFICATION_LOG_MODEL = 'keel_accounts.NotificationLog'
KEEL_API_KEY = os.environ.get('KEEL_API_KEY', '')  # Shared key for product → Keel API (legacy)

# Suite-wide helm-feed bearer used by Keel's /audit/ aggregator when calling
# each product's /api/v1/audit-feed/ endpoint. Same secret each product accepts
# (and uses outbound for helm-feed). Without this Keel sends an empty bearer
# and every product chip in /audit/ shows "unauthorized".
HELM_FEED_API_KEY = os.environ.get('HELM_FEED_API_KEY', '')

# Per-product API keys — preferred over ``KEEL_API_KEY``. Each product is
# provisioned its own key so a compromised product container can only
# forge requests attributed to itself, not to the whole fleet. Format:
# ``KEEL_API_KEY_<PRODUCT>`` env vars map into this dict. Unset entries
# simply do not create an accepted credential for that product.
KEEL_PRODUCT_API_KEYS = {
    code: os.environ.get(f'KEEL_API_KEY_{code.upper()}', '')
    for code in (
        'helm', 'harbor', 'beacon', 'lookout', 'bounty',
        'admiralty', 'purser', 'manifest', 'yeoman',
    )
}
KEEL_PRODUCT_API_KEYS = {k: v for k, v in KEEL_PRODUCT_API_KEYS.items() if v}
DEMO_MODE = os.environ.get('DEMO_MODE', 'False').lower() in ('true', '1', 'yes')
# DEMO_ROLES = which usernames the demo-login buttons (and `/demo-login/`
# endpoint) accept. Configurable via env so the cross-suite demo can add
# personas like ``agency_admin`` without a code push.
_DEMO_ROLES_ENV = os.environ.get('DEMO_ROLES', '')
DEMO_ROLES = (
    [r.strip() for r in _DEMO_ROLES_ENV.split(',') if r.strip()]
    if _DEMO_ROLES_ENV else
    ['admin', 'system_admin', 'agency_admin']
)
KEEL_AUDIT_LOG_MODEL = 'keel_accounts.AuditLog'

# Content-Security-Policy for Keel's own pages (the IdP login, admin
# console, /audit/). Same policy shape as every product; Keel was the one
# service in the suite sending no CSP at all. 'unsafe-inline' stays while
# templates migrate to nonces (see keel.security.middleware).
KEEL_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'nonce-{nonce}' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'nonce-{nonce}' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)

# This service IS the IdP. Set on Keel only — products leave it unset
# (or False). ``keel.core.utils.is_keel_idp()`` reads this to gate
# identity-edit surfaces (username/email/password/avatar) so they only
# render where the canonical row lives.
KEEL_IS_IDP = os.environ.get('KEEL_IS_IDP', 'False').lower() in ('true', '1', 'yes')

# Avatar storage (Phase 2 of suite-wide profile, keel >= 0.27.0).
# When KEEL_AVATAR_BUCKET is set, ``keel.accounts.storage.avatar_storage()``
# resolves to django-storages S3Boto3Storage (CloudFront via custom_domain).
# Unset = local FileSystemStorage fallback (dev). The AWS credentials are
# read directly from the environment by django-storages — no Django setting
# needed for those.
KEEL_AVATAR_BUCKET = os.environ.get('KEEL_AVATAR_BUCKET', '')
KEEL_AVATAR_REGION = os.environ.get('KEEL_AVATAR_REGION', 'us-east-1')
KEEL_AVATAR_CDN_BASE_URL = os.environ.get('KEEL_AVATAR_CDN_BASE_URL', '')

# SMS via Twilio (set env vars on Railway to enable)
KEEL_SMS_BACKEND = os.environ.get('KEEL_SMS_BACKEND', None)  # Set to 'twilio' to enable
TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN', '')
TWILIO_FROM_NUMBER = os.environ.get('TWILIO_FROM_NUMBER', '')

# Calendar sync (keel.calendar)
KEEL_CALENDAR_PROVIDER = os.environ.get('KEEL_CALENDAR_PROVIDER', None)  # 'google' or 'microsoft'
KEEL_CALENDAR_EVENT_MODEL = None  # Products set this to their concrete model
KEEL_CALENDAR_SYNC_LOG_MODEL = None

# ---------------------------------------------------------------------------
# Security
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True
# ---------------------------------------------------------------------------
if not DEBUG:
    # Railway's proxy handles HTTP→HTTPS redirect; don't do it in Django
    # (breaks Railway's internal healthcheck which sends plain HTTP)
    SECURE_SSL_REDIRECT = False
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # 30 days (pre-gov-launch; tighten before go-live)
SESSION_SAVE_EVERY_REQUEST = True

# Upload limits
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10MB

# ---------------------------------------------------------------------------
# Sites framework
# ---------------------------------------------------------------------------
SITE_ID = 1
SITE_DOMAIN = os.environ.get('SITE_DOMAIN', 'keel.docklabs.ai')

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{asctime} {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.environ.get('LOG_LEVEL', 'INFO'),
    },
    'loggers': {
        'django': {'level': 'WARNING'},
        'keel': {'level': 'DEBUG' if DEBUG else 'INFO'},
    },
}

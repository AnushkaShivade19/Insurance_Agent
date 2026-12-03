import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import dotenv_values

from core.providers import find_keys

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
ROOT_DIR = BASE_DIR.parent  # holds .env and frontend/
# Real environment variables win over .env. os.environ is not changed, so a restart sees an edited .env.
ENV_FILE = ROOT_DIR / ".env"
ENV_SAVED = ENV_FILE.stat().st_mtime if ENV_FILE.exists() else 0
ENV = {**dotenv_values(ENV_FILE), **os.environ}


def env(name, default=""):
    value = ENV.get(name)
    return default if value is None else value


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


# --------------------------------------------------
# SECURITY
# --------------------------------------------------
TESTING = "test" in sys.argv
DEBUG = env_bool("DEBUG", True)

SECRET_KEY = env("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DEBUG is off.")
    SECRET_KEY = "django-insecure-development-only"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,.vercel.app")
# The phone app's web preview (npx expo start --web), allowed only while DEBUG is on.
APP_DEV_ORIGINS = env_list("APP_DEV_ORIGINS", "http://localhost:8081")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "https://*.vercel.app")

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env("SECURE_HSTS_SECONDS", "3600"))

# --------------------------------------------------
# APPLICATIONS
# --------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.humanize",
    "rest_framework",
    "rest_framework.authtoken",  # token sign-in for API clients other than the website
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    # Lowest layer first: an app may import only from apps above it in this list, and from core.
    "speech",
    "accounts",
    "insurance",
    "claims",
    "knowledge",
    "assessment",
    "chatbot",
    "evals",
    "mcpserver",
    "portal",
    "oauth2_provider",  # OAuth 2.1 for the MCP server (mcpserver/oauth.py)
]

SITE_ID = int(env("SITE_ID", "1"))

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",  # smaller answers on 2G/3G; Django pads it against BREACH
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.app_client.AppClientMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------
# DATABASE
# Tests always use SQLite, so `manage.py test` never touches the hosted database.
# --------------------------------------------------
SQLITE_URL = f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}"
DATABASE_URL = "sqlite://:memory:" if TESTING else (env("DATABASE_URL") or SQLITE_URL)
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=600,
        conn_health_checks=True,
        ssl_require=DATABASE_URL.startswith("postgres") and not DEBUG,
    )
}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_URL = "/me"
LOGIN_REDIRECT_URL = "/me"
LOGOUT_REDIRECT_URL = "/"

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

if TESTING:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast, for tests only

# --------------------------------------------------
# INTERNATIONALIZATION
# --------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# --------------------------------------------------
# STATIC & MEDIA
# --------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_USE_FINDERS = True  # serves admin static files even without collectstatic

# The built React app. Its files are served from the site root.
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    WHITENOISE_ROOT = FRONTEND_DIST


WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}


def WHITENOISE_ADD_HEADERS_FUNCTION(headers, path, url):
    # A new service worker must be noticed at once; photos change rarely.
    if url == "/sw.js":
        headers["Cache-Control"] = "no-cache"
        headers["Service-Worker-Allowed"] = "/"
    elif url.startswith("/img/"):
        headers["Cache-Control"] = "public, max-age=2592000, stale-while-revalidate=86400"


def WHITENOISE_IMMUTABLE_FILE_TEST(path, url):
    return url.startswith("/assets/")  # Vite puts a content hash in these names


STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG or TESTING
            else "whitenoise.storage.CompressedStaticFilesStorage"
        )
    },
}

MEDIA_URL = "/media/"
# Vercel's disk is read-only apart from /tmp, which is wiped between requests: use object storage for real uploads.
MEDIA_ROOT = Path("/tmp/media") if env("VERCEL") else BASE_DIR / "media"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.rest.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.MultiPartParser"],
    "EXCEPTION_HANDLER": "core.rest.exception_handler",
    "COERCE_DECIMAL_TO_STRING": False,
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------
# NOTIFICATIONS
# --------------------------------------------------
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "BimaSakhi <noreply@bimasakhi.in>")
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend"
)
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", "")
TWILIO_PHONE_NUMBER = env("TWILIO_PHONE_NUMBER", "")

# --------------------------------------------------
# AI: LLM AND RETRIEVAL
# --------------------------------------------------
# Empty models mean: the defaults for the key's provider, in core/providers.py.
LLM_AGENT_MODEL = env("LLM_AGENT_MODEL")
LLM_ROUTER_MODEL = env("LLM_ROUTER_MODEL")
LLM_KEYS = find_keys(ENV, LLM_AGENT_MODEL)
LLM_TIMEOUT = int(env("LLM_TIMEOUT", "20"))  # a slow provider is skipped sooner; healthy ones answer in 1-5 s
# Needs a Gemini key. Without one, retrieval uses keywords only.
EMBEDDING_MODEL = env("EMBEDDING_MODEL", "gemini-embedding-2")
EMBEDDING_DIMENSIONS = int(env("EMBEDDING_DIMENSIONS", "768"))
AGENT_MAX_STEPS = int(env("AGENT_MAX_STEPS", "5"))
AGENT_HISTORY_MESSAGES = int(env("AGENT_HISTORY_MESSAGES", "10"))
CHAT_RATE_LIMIT_PER_MINUTE = int(env("CHAT_RATE_LIMIT_PER_MINUTE", "20"))
CHAT_MAX_MESSAGE_CHARS = 1500

# MCP server and its OAuth 2.1 (mcpserver/). Scopes are listed in mcpserver/tools.py.
MCP_RATE_LIMIT_PER_MINUTE = int(env("MCP_RATE_LIMIT_PER_MINUTE", "60"))
OAUTH2_PROVIDER = {
    "SCOPES": {
        "knowledge:read": "Search insurance documents and read policy summaries",
        "chat": "Ask Sakhi questions for you",
        "policies:read": "See your own policies",
        "claims:read": "See your own claims",
        "claims:review": "Review claims (claims officers only)",
        "evals:read": "Read chat quality reports (analysts only)",
    },
    "DEFAULT_SCOPES": ["knowledge:read"],
    "PKCE_REQUIRED": True,
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https", "http"],  # http only to localhost: checked in mcpserver/oauth.register
    "ACCESS_TOKEN_EXPIRE_SECONDS": 3600,
    "REFRESH_TOKEN_EXPIRE_SECONDS": 30 * 24 * 3600,
    "ROTATE_REFRESH_TOKEN": True,
    "AUTHORIZATION_CODE_EXPIRE_SECONDS": 120,
}

# Keyword search in PostgreSQL's full-text index (False: the older in-memory index, loaded at the first search)
SEARCH_IN_DATABASE = env_bool("SEARCH_IN_DATABASE", True)

# Semantic cache of public answers (chatbot/cache.py)
SEMANTIC_CACHE_ENABLED = env_bool("SEMANTIC_CACHE_ENABLED", True)
SEMANTIC_CACHE_THRESHOLD = float(env("SEMANTIC_CACHE_THRESHOLD", "0.93"))
SEMANTIC_CACHE_TTL_HOURS = int(env("SEMANTIC_CACHE_TTL_HOURS", "72"))

# --------------------------------------------------
# AI: SPEECH (providers are tried in this order)
# --------------------------------------------------
SARVAM_API_KEY = env("SARVAM_API_KEY", "")
SARVAM_STT_MODEL = env("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_TTS_MODEL = env("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_TTS_SPEAKER = env("SARVAM_TTS_SPEAKER", "priya")
BHASHINI_USER_ID = env("BHASHINI_USER_ID", "")
BHASHINI_API_KEY = env("BHASHINI_API_KEY", "")
BHASHINI_PIPELINE_ID = env("BHASHINI_PIPELINE_ID", "64392f96daac500b55c543cd")
# A provider without a key is skipped. With none left, the browser's own recognition is used.
SPEECH_STT_PROVIDERS = env_list("SPEECH_STT_PROVIDERS", "bhashini,sarvam,groq")
SPEECH_TTS_PROVIDERS = env_list("SPEECH_TTS_PROVIDERS", "bhashini,sarvam,edge")
SPEECH_TIMEOUT = int(env("SPEECH_TIMEOUT", "20"))

# --------------------------------------------------
# CLAIM DOCUMENTS
# --------------------------------------------------
CLAIM_DOCUMENT_MAX_BYTES = int(env("CLAIM_DOCUMENT_MAX_BYTES", str(4 * 1024 * 1024)))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        name: {"level": "ERROR" if TESTING else env("APP_LOG_LEVEL", "INFO")}
        for name in ("chatbot", "knowledge", "assessment", "speech", "claims", "insurance")
    },
}

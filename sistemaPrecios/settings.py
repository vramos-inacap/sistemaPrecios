"""
Configuración del proyecto sistemaPrecios (creado con django-admin startproject).

Un solo archivo de settings para todos los entornos. Lo que cambia entre
desarrollo y producción se controla con variables del archivo .env:

    DEBUG=True   -> desarrollo (correos en consola, tienda de demostración activa)
    DEBUG=False  -> producción (HTTPS obligatorio, cookies seguras, etc.)

Al ejecutar `python manage.py test` se activa automáticamente el modo de pruebas.

Los secretos (SECRET_KEY, clave de MySQL, clave del correo) NO se escriben aquí:
se leen del archivo .env, que no se sube a GitHub (OWASP A02).
"""
import os
import sys
from pathlib import Path

from django.contrib.messages import constants as mensajes
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")  # lee el archivo .env y lo carga como variables de entorno


def leer(nombre, defecto=""):
    return os.environ.get(nombre, defecto)


def leer_bool(nombre, defecto="False"):
    return leer(nombre, defecto).lower() in ("1", "true", "si", "sí", "yes")


def leer_lista(nombre, defecto=""):
    return [x.strip() for x in leer(nombre, defecto).split(",") if x.strip()]


# ¿Se está ejecutando "python manage.py test"?
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"

DEBUG = leer_bool("DEBUG", "False")

SECRET_KEY = leer("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or TESTING:
        SECRET_KEY = "clave-solo-para-desarrollo-no-usar-en-produccion"  # nosec B105
    else:
        raise ImproperlyConfigured("Falta SECRET_KEY en el archivo .env")

ALLOWED_HOSTS = leer_lista("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = leer_lista("CSRF_TRUSTED_ORIGINS")
# Hallazgo de OWASP ZAP (Etapa 3): la cookie del token CSRF no tenía HttpOnly. El sistema
# no lee esa cookie desde JavaScript (el token va en un campo oculto del formulario), así
# que se marca HttpOnly para que un script malicioso tampoco pueda leerla.
CSRF_COOKIE_HTTPONLY = True


# Aplicaciones -----------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps del proyecto (creadas como con "python manage.py startapp")
    "auditoria",
    "cuentas",
    "precios",
    "tienda_demo",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Sirve los archivos estáticos (CSS, JS, íconos, fuentes) también con DEBUG=False,
    # es decir, dentro del contenedor de producción con Gunicorn.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # OWASP A01: todas las páginas exigen haber iniciado sesión (salvo el login).
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Cabeceras de seguridad extra (Content-Security-Policy)
    "auditoria.middleware.CabecerasSeguridadMiddleware",
]

ROOT_URLCONF = "sistemaPrecios.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cuentas.context_processors.rol_usuario",
            ],
        },
    },
]

WSGI_APPLICATION = "sistemaPrecios.wsgi.application"


# Base de datos: MySQL ------------------------------------------------------------
# PyMySQL se registra como conector en sistemaPrecios/__init__.py.
# Con DB_ENGINE=sqlite en el .env se puede probar sin MySQL.

if leer("DB_ENGINE", "mysql") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": leer("DB_NAME", "sistema_precios"),
            "USER": leer("DB_USER", "root"),
            "PASSWORD": leer("DB_PASSWORD"),
            "HOST": leer("DB_HOST", "127.0.0.1"),
            "PORT": leer("DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                # Modo estricto: MySQL rechaza datos inválidos en vez de "arreglarlos" (integridad)
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
            "TEST": {"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_unicode_ci"},
        }
    }
    if leer("DB_SSL_CA"):  # conexión cifrada con la base de datos en la nube
        DATABASES["default"]["OPTIONS"]["ssl"] = {"ca": leer("DB_SSL_CA")}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Contraseñas e inicio de sesión ------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# Bloqueo temporal tras varios intentos fallidos (contra ataques de fuerza bruta)
LOGIN_MAX_INTENTOS = 5
LOGIN_BLOQUEO_MINUTOS = 15

SESSION_COOKIE_AGE = 60 * 60 * 8  # la sesión dura máximo una jornada (8 horas)
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Seguridad extra solo en producción (con DEBUG=False). OWASP A02: todo por HTTPS.
if not DEBUG and not TESTING:
    SECURE_SSL_REDIRECT = leer_bool("SECURE_SSL_REDIRECT", "True")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# Idioma y zona horaria ---------------------------------------------------------

LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# Los mensajes de error de Django usan el color "danger" de Bootstrap
MESSAGE_TAGS = {mensajes.ERROR: "danger"}

STATIC_URL = "static/"
# Los archivos estáticos viven dentro de la app principal (precios/static/), y Django los
# encuentra solo con AppDirectoriesFinder; por eso no hace falta STATICFILES_DIRS.
STATIC_ROOT = BASE_DIR / "staticfiles"


# Caché: el dashboard guarda sus datos 5 minutos para cargar en < 2 s (RNF-03) ---

# Caché en la base de datos (defectos D-01 y D-02): la comparten todos los procesos
# de Gunicorn y el planificador. Antes era memoria local de cada proceso, por lo que
# el bloqueo de login se contaba por separado en cada uno y el dashboard no se
# enteraba de las extracciones hechas por el planificador. La tabla la crea la
# migración precios/0002_tabla_cache.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_sistema"}}
EXTRACCION_EN_SEGUNDO_PLANO = not TESTING
DASHBOARD_CACHE_SEGUNDOS = 300


# Correo para las alertas (RF-04) -----------------------------------------------
# En desarrollo los correos se muestran en la consola donde corre runserver.

EMAIL_BACKEND = leer("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = leer("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(leer("EMAIL_PORT", "587"))
EMAIL_HOST_USER = leer("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = leer("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = leer("DEFAULT_FROM_EMAIL", "alertas@sistema-precios.local")


# Extracción de precios -----------------------------------------------------------

# El bot se identifica honestamente ante las tiendas (ética)
SCRAPER_USER_AGENT = "SistemaPreciosBot/1.0 (+proyecto academico; contacto: alertas@sistema-precios.local)"
# Protección SSRF: solo en desarrollo se permite consultar 127.0.0.1 (ahí vive la tienda demo)
SCRAPER_PERMITIR_RED_LOCAL = DEBUG and not TESTING


# Registro de eventos (logs) para la auditoría (Ley 21.459) ------------------------

(BASE_DIR / "logs").mkdir(exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{asctime} [{levelname}] {name}: {message}", "style": "{"}},
    "handlers": {
        "consola": {"class": "logging.StreamHandler", "formatter": "simple"},
        "archivo": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "auditoria.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 10,
            "formatter": "simple",
            "encoding": "utf-8",
        },
    },
    "loggers": {
        "auditoria": {"handlers": [] if TESTING else ["consola", "archivo"], "level": "INFO"},
        "precios": {"handlers": ["consola"], "level": "CRITICAL" if TESTING else "INFO"},
    },
}

# Modo pruebas: hash de contraseñas rápido solo para que los tests corran veloces
if TESTING:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # nosec B303

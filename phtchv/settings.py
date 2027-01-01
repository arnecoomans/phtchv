"""
Django settings for phtchv - a reusable photo archive. One deployment is one
site (N8 is the first): its name, words and secrets come from .env.
"""

import sys
from pathlib import Path

import environ
from django.utils.translation import gettext_lazy as _


BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
  DEBUG=(bool, False),
)
environ.Env.read_env(BASE_DIR / '.env')

# The site's theme: themes/<THEME>/. Its templates come before templates/
# (a theme holds only what it changes; the rest falls back), its static
# files are served under theme/ - {% static 'theme/theme.css' %}, whatever
# the theme is called.
THEME = env('THEME', default='n8')
THEME_DIR = BASE_DIR / 'themes' / THEME
if not THEME_DIR.is_dir():
  from django.core.exceptions import ImproperlyConfigured
  raise ImproperlyConfigured(f"THEME={THEME!r}, but there's no themes/{THEME}/ folder.")


# Security
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=[])
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])
# Cookies only over HTTPS; off while developing (runserver speaks plain HTTP).
SESSION_COOKIE_SECURE = env.bool('SESSION_COOKIE_SECURE', default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool('CSRF_COOKIE_SECURE', default=not DEBUG)
# HSTS: start low (3600), raise once all is well (31536000). 0: none.
SECURE_HSTS_SECONDS = env.int('SECURE_HSTS_SECONDS', default=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# http -> https is nginx's job; no HSTS preload.
SILENCED_SYSTEM_CHECKS = ['security.W008', 'security.W021']


# Application definition

INSTALLED_APPS = [
  'django.contrib.admin',
  'django.contrib.auth',
  'django.contrib.contenttypes',
  'django.contrib.sessions',
  'django.contrib.messages',
  'django.contrib.staticfiles',
  'django.contrib.postgres',  # unaccent: accent-free search on PostgreSQL (cmnsd.models.search)
  'people',
  'places',
  'photos',
  'core',
  'cmnsd',
  'sorl.thumbnail',
]

MIDDLEWARE = [
  'django.middleware.security.SecurityMiddleware',
  'django.contrib.sessions.middleware.SessionMiddleware',
  # The browser's language for everyone without a choice of their own; a
  # user's own choice wins (UserLanguageMiddleware, below).
  'django.middleware.locale.LocaleMiddleware',
  'django.middleware.common.CommonMiddleware',
  'django.middleware.csrf.CsrfViewMiddleware',
  'django.contrib.auth.middleware.AuthenticationMiddleware',
  'cmnsd.middleware.user_language.UserLanguageMiddleware',
  'django.contrib.messages.middleware.MessageMiddleware',
  'django.middleware.clickjacking.XFrameOptionsMiddleware',
  'cmnsd.middleware.html_output.HtmlOutputMiddleware',
]

ROOT_URLCONF = 'phtchv.urls'

TEMPLATES = [
  {
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [THEME_DIR / 'templates', BASE_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {
      'context_processors': [
        'django.template.context_processors.debug',
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'cmnsd.context_processors.setting_data.setting_data',
        'cmnsd.context_processors.edit_mode.edit_mode',
        'core.context_processors.terms.terms',
      ],
      'builtins': [
        'django.templatetags.i18n',
        'django.templatetags.static',
      ],
    },
  },
]

WSGI_APPLICATION = 'phtchv.wsgi.application'


# Database: SQLite unless DATABASE_URL says otherwise (postgres://... in production).
DATABASES = {
  'default': env.db('DATABASE_URL', default=f'sqlite:///{BASE_DIR / "db.sqlite3"}'),
}
# SQLite can't hold Tag's nulls_distinct=False constraint: Django's
# validation guards it there; PostgreSQL has it.
if DATABASES['default']['ENGINE'].endswith('sqlite3'):
  SILENCED_SYSTEM_CHECKS.append('models.W047')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


AUTH_PASSWORD_VALIDATORS = [
  {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
  {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
  {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
  {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Europe/Amsterdam'
USE_I18N = True
USE_TZ = True
LANGUAGES = (
  ('en', _('English')),
  ('nl', _('Dutch')),
)
LOCALE_PATHS = [BASE_DIR / 'locale']


# Static files
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'public' / 'static'
STATICFILES_DIRS = [('theme', THEME_DIR / 'static'), BASE_DIR / 'static']

# Hashed static names in production (collectstatic on every deploy); plain
# names in tests, where there's no collected manifest.
TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
STORAGES = {
  'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
  'staticfiles': {'BACKEND': (
    'django.contrib.staticfiles.storage.StaticFilesStorage' if TESTING
    else 'cmnsd.storage.ManifestStaticFilesStorage'
  )},
}

# Media: private/, never served directly - images go through a view that
# checks visibility, then sendfile (nginx in production).
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'private'
SENDFILE_ROOT = MEDIA_ROOT
SENDFILE_URL = '/protected/'   # nginx: location /protected/ { internal; alias .../private/; }
SENDFILE_BACKEND = env('SENDFILE_BACKEND', default='django_sendfile.backends.simple')


# Email: EMAIL_URL in .env (smtp+tls://user:password@host:587). Without it:
# the console.
_email = env.email_url('EMAIL_URL', default='consolemail://')
MAILERS = {
  'default': {
    'BACKEND': _email['EMAIL_BACKEND'],
    **({'OPTIONS': {
      'host': _email['EMAIL_HOST'],
      'port': _email['EMAIL_PORT'],
      'username': _email['EMAIL_HOST_USER'],
      'password': _email['EMAIL_HOST_PASSWORD'],
      'use_tls': _email.get('EMAIL_USE_TLS', False),
      'use_ssl': _email.get('EMAIL_USE_SSL', False),
      'timeout': 10,
    }} if _email['EMAIL_HOST'] else {}),
  },
}
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='noreply@localhost')
REGISTRATION_NOTIFY_EMAIL = env('REGISTRATION_NOTIFY_EMAIL', default=None)


# The site
SITE_NAME = env('SITE_NAME', default='N8')
META_DESCRIPTION = env('META_DESCRIPTION', default='The night, still here.')

# The words this site uses for phtchv's generic models: (singular, plural).
# Models keep generic names (Person, Location, Album); templates say these
# (core.context_processors.terms). Another site: other words, same code.
PHTCHV_TERMS = {
  'person': (_('person'), _('people')),
  # Who's in a photo (Appearance): the label on a photo, and on an album
  # (its people come from its photos).
  'appearance': (_('pictured'), _('pictured')),
  'person_group': (_('group'), _('groups')),
  'location': (_('venue'), _('venues')),
  'album': (_('event'), _('events')),
  'photo': (_('photo'), _('photos')),
}

# Named thumbnail sizes (sorl get_thumbnail() arguments: geometry plus
# options), so a URL can't make the server render arbitrary variants.
# Made on first view, or ahead with `manage.py thumbnails` (import_photos
# does that for what it adds).
PHTCHV_THUMBNAILS = {
  'square': {'geometry': '600x600', 'crop': 'center'},     # grids
  'large': {'geometry': '1600x1600', 'upscale': False},    # the photo page
}
# sorl: JPEGs decoded at reduced size (photos/thumbnail_engine.py), a
# key-value store safe for parallel requests (photos/thumbnail_kvstore.py).
# Thumbnails go to private/thumbs/, served like the photos.
THUMBNAIL_ENGINE = 'photos.thumbnail_engine.Engine'
THUMBNAIL_KVSTORE = 'photos.thumbnail_kvstore.KVStore'
THUMBNAIL_PREFIX = 'thumbs/'
THUMBNAIL_DEBUG = env.bool('THUMBNAIL_DEBUG', default=False)

# Where `manage.py import_photos` may read from - nothing outside it.
IMPORT_ROOT = Path(env('IMPORT_ROOT', default=str(BASE_DIR / 'n8_import')))


# CMNSD
# New rows start as concept: the owner publishes.
CMNSD_DEFAULT_MODEL_STATUS = 'c'
# Community (signed in) unless chosen otherwise.
DEFAULT_MODEL_VISIBILITY = 'c'
# Who counts as "family" for a row's owner: their Preferences.family.
CMNSD_VISIBILITY_FAMILY_LOOKUP_STORAGE = 'user__preferences__family'
# What visitors see for visibility 'f' - N8: friends. Only the word: who
# may see such a row stays the same (the owner's Preferences.family).
CMNSD_VISIBILITY_FAMILY_LABEL = env('CMNSD_VISIBILITY_FAMILY_LABEL', default='Friends')
CMNSD_MARKDOWN_EXTENSIONS = [
  'fenced_code', 'nl2br', 'tables',
  'cmnsd.markdown.autolink:AutolinkExtension', 'cmnsd.markdown.external_links:ExternalLinksExtension',
]
# New accounts wait for approval.
CMNSD_REGISTRATION_REQUIRES_APPROVAL = env.bool('CMNSD_REGISTRATION_REQUIRES_APPROVAL', default=True)
CMNSD_REGISTRATION_REASON_HELP = _("Who are you - were you there, or who told you about this site?")
CMNSD_LOGIN_LINKS = env.bool('CMNSD_LOGIN_LINKS', default=False)
# "No account yet? Register" on the sign-in page (also in the header).
CMNSD_REGISTRATION_LINK = True
CMNSD_PARENT_COMPOUNDER = ': '
CMNSD_HIGHLIGHT_TAG = 'mark'
CMNSD_DEBUG_PRETTIFY = env.bool('CMNSD_DEBUG_PRETTIFY', default=False)
CMNSD_LOAD_ON_READY = env.bool('CMNSD_LOAD_ON_READY', default=True)
CMNSD_SEARCH_CHARACTER = env('CMNSD_SEARCH_CHARACTER', default='q')

LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'

# Sign-in throttle first: an account or address over its limit is refused
# before any password is checked.
AUTHENTICATION_BACKENDS = [
  'cmnsd.login_throttle.ThrottleBackend',
  'django.contrib.auth.backends.ModelBackend',
]
# Proxies in front of Django (nginx: 1) - 0 locally.
CMNSD_PROXY_COUNT = env.int('CMNSD_PROXY_COUNT', default=0)
if CMNSD_PROXY_COUNT:
  SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# One cache for all workers (the sign-in throttle counts in it); table made
# by `manage.py createcachetable`.
CACHES = {
  'default': {
    'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
    'LOCATION': 'django_cache',
  },
}

LOGGING = {
  'version': 1,
  'disable_existing_loggers': False,
  'handlers': {'console': {'class': 'logging.StreamHandler'}},
  'loggers': {
    'django': {'handlers': ['console'], 'level': 'WARNING'},
    'django.request': {'handlers': ['console'], 'level': 'ERROR', 'propagate': False},
    'cmnsd': {'handlers': ['console'], 'level': 'INFO'},
  },
}

if DEBUG and not TESTING:
  INSTALLED_APPS += ['debug_toolbar']
  MIDDLEWARE.insert(0, 'debug_toolbar.middleware.DebugToolbarMiddleware')
  INTERNAL_IPS = ['127.0.0.1']

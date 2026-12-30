
import os
from dotenv import dotenv_values

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load .env file
_DOTENV_SETTINGS = dotenv_values(
    os.path.join(BASE_DIR, '.env')
)


def get_setting(key, default=None):
    """Get setting from environment or .env file."""
    value = os.environ.get(key)

    if value is None:
        value = _DOTENV_SETTINGS.get(key)

    if value is None or value == '':
        return default

    return value.strip() if isinstance(value, str) else value


def get_bool_setting(key, default=False):
    value = get_setting(key)

    if value is None:
        return default

    return str(value).strip().lower() in (
        'true', '1', 'yes', 'on'
    )


def postgres_url(database_url):
    if not database_url:
        return None

    if database_url.startswith('postgres://'):
        return database_url.replace(
            'postgres://',
            'postgresql+psycopg2://',
            1
        )

    if database_url.startswith('postgresql://'):
        return database_url.replace(
            'postgresql://',
            'postgresql+psycopg2://',
            1
        )

    return database_url


class Config:

    SECRET_KEY = get_setting(
        'SECRET_KEY',
        'development-only-secret-key'
    )
    DEBUG = get_bool_setting('FLASK_DEBUG', False)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = get_bool_setting(
        'SESSION_COOKIE_SECURE',
        bool(os.environ.get('VERCEL'))
    )

    # Admin account is provisioned from private deployment settings.
    ADMIN_EMAIL = get_setting('ADMIN_EMAIL')
    ADMIN_PASSWORD = get_setting('ADMIN_PASSWORD')
    ADMIN_NAME = get_setting('ADMIN_NAME', 'System Administrator')
    ADMIN_PHONE = get_setting('ADMIN_PHONE', '')

    # Database configuration
    DATABASE_URL = get_setting('DATABASE_URL')

    if DATABASE_URL:
        SQLALCHEMY_DATABASE_URI = postgres_url(DATABASE_URL)
    else:
        SQLALCHEMY_DATABASE_URI = (
            'sqlite:///' +
            os.path.join(BASE_DIR, 'share_and_reuse.db')
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }

    # Upload configuration
    if os.environ.get('VERCEL'):
        UPLOAD_FOLDER = '/tmp/uploads'
    else:
        UPLOAD_FOLDER = os.path.join(
            BASE_DIR,
            'static',
            'uploads'
        )

    MAX_CONTENT_LENGTH = 16 * 1024 * 1024

    # Food image classification
    FOOD_CLASSIFIER_URL = get_setting('FOOD_CLASSIFIER_URL')
    FOOD_CLASSIFIER_TOKEN = get_setting('FOOD_CLASSIFIER_TOKEN')

      # ==================================
    # Brevo SMTP configuration
    # ==================================

    SMTP_HOST = get_setting(
        'SMTP_HOST',
        'smtp-relay.brevo.com'
    )

    SMTP_PORT = int(
        get_setting('SMTP_PORT', '587')
    )

    SMTP_USERNAME = get_setting('SMTP_USERNAME')

    SMTP_PASSWORD = get_setting('SMTP_PASSWORD')

    SMTP_FROM = get_setting(
        'SMTP_FROM',
        SMTP_USERNAME
    )

    SMTP_USE_TLS = get_bool_setting(
        'SMTP_USE_TLS',
        True
    )

    SMTP_USE_SSL = get_bool_setting(
        'SMTP_USE_SSL',
        False
    )

    SMTP_TIMEOUT = int(
        get_setting('SMTP_TIMEOUT', '30')
    )

    # Prevent conflicting SSL and TLS settings
    if SMTP_USE_TLS and SMTP_USE_SSL:
        raise ValueError(
            'SMTP_USE_TLS and SMTP_USE_SSL cannot both be true.'
        )

    if SMTP_USE_SSL and SMTP_PORT != 465:
        raise ValueError(
            'SMTP SSL should use port 465.'
        )

    if SMTP_USE_TLS and SMTP_PORT != 587:
        raise ValueError(
            'SMTP STARTTLS should use port 587.'
        )

    # Allowed upload extensions
    ALLOWED_EXTENSIONS = {
        'png',
        'jpg',
        'jpeg',
        'webp',
        'gif'
    }


class LocalConfig(Config):
    pass

import os
from dotenv import dotenv_values

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
_DOTENV_SETTINGS = dotenv_values(os.path.join(BASE_DIR, '.env'))
_DATABASE_DOTENV_URL = _DOTENV_SETTINGS.get('DATABASE_URL')
_SMTP_DOTENV_SETTINGS = {
    key: value
    for key, value in _DOTENV_SETTINGS.items()
    if key.startswith('SMTP_')
}
del _DOTENV_SETTINGS


class Config:

    SECRET_KEY = os.environ.get(
        'SECRET_KEY',
        'development-only-secret-key'
    )

    # Database configuration
    DATABASE_URL = os.environ.get('DATABASE_URL')

    if DATABASE_URL:
        # Handle PostgreSQL connection URLs
        if DATABASE_URL.startswith('postgres://'):
            DATABASE_URL = DATABASE_URL.replace(
                'postgres://',
                'postgresql://',
                1
            )

        SQLALCHEMY_DATABASE_URI = DATABASE_URL

    else:
        # Local development database
        SQLALCHEMY_DATABASE_URI = (
            'sqlite:///' +
            os.path.join(BASE_DIR, 'share_and_reuse.db')
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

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

    # Optional Hugging Face compatible image-classification endpoint.
    FOOD_CLASSIFIER_URL = os.environ.get('FOOD_CLASSIFIER_URL')
    FOOD_CLASSIFIER_TOKEN = os.environ.get('FOOD_CLASSIFIER_TOKEN')

    # Registration email verification
    SMTP_HOST = os.environ.get('SMTP_HOST') or _SMTP_DOTENV_SETTINGS.get('SMTP_HOST')
    SMTP_PORT = int(os.environ.get('SMTP_PORT') or _SMTP_DOTENV_SETTINGS.get('SMTP_PORT') or '587')
    SMTP_USERNAME = os.environ.get('SMTP_USERNAME') or _SMTP_DOTENV_SETTINGS.get('SMTP_USERNAME')
    SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD') or _SMTP_DOTENV_SETTINGS.get('SMTP_PASSWORD')
    SMTP_FROM = os.environ.get('SMTP_FROM') or _SMTP_DOTENV_SETTINGS.get('SMTP_FROM')
    SMTP_USE_TLS = (
        os.environ.get('SMTP_USE_TLS')
        or _SMTP_DOTENV_SETTINGS.get('SMTP_USE_TLS')
        or 'true'
    ).lower() == 'true'

    ALLOWED_EXTENSIONS = {
        'png', 'jpg', 'jpeg', 'webp', 'gif'
    }


class LocalConfig(Config):
    DATABASE_URL = os.environ.get('DATABASE_URL') or _DATABASE_DOTENV_URL

    if DATABASE_URL:
        if DATABASE_URL.startswith('postgres://'):
            DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)
        SQLALCHEMY_DATABASE_URI = DATABASE_URL

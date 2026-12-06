import os

os.environ.setdefault("DJANGO_SECRET_KEY", "dev-only-insecure-key-do-not-use-in-production")

from .base import * 

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
CELERY_TASK_ALWAYS_EAGER = True

MIDDLEWARE = [m for m in MIDDLEWARE if not m.startswith("whitenoise")]

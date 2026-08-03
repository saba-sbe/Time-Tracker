import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

try:
    from celery import Celery
except Exception:
    class _FallbackCelery:
        def __init__(self, name):
            self.main = name
            self.conf = {}

        def config_from_object(self, *args, **kwargs):
            return None

        def autodiscover_tasks(self):
            return None

        def task(self, func=None, **kwargs):
            def decorator(inner):
                inner.delay = inner
                return inner
            return decorator(func) if func else decorator

    Celery = _FallbackCelery

app = Celery("time_tracker")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

from django.apps import AppConfig

class TagsAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.tags"
    label = "tags"
    verbose_name = "Tags"
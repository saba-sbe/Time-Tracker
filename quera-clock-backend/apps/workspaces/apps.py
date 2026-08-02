from django.apps import AppConfig

class WorkSpacesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.workspaces'
    label = 'workspaces'
    verbose_name = 'Workspaces'

    def ready(self):
        from . import signals
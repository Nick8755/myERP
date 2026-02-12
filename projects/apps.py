from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

class ProjectsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = 'projects'
    verbose_name = _('Project and Task Management')

    def ready(self):
        'Here we will import signals when we switch to Neo4j integration'
        # import projects.signals
        pass

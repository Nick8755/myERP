from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'

    verbose_name = '00. System Core' # Ensures it appears at the top in admin interface

    def ready(self):

        pass

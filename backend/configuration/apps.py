from django.apps import AppConfig


class ConfigurationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'configuration' # Changed from 'backend.configuration'
    verbose_name = 'System Configuration' 
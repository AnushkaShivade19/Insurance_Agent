from django.apps import AppConfig


class KnowledgeConfig(AppConfig):
    """What BimaSakhi can search: this site's content and real policy documents, cut into passages."""
    default_auto_field = "django.db.models.BigAutoField"
    name = "knowledge"

    def ready(self):
        from . import signals  # noqa: F401

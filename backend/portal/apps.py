from django.apps import AppConfig
from django.conf import settings
from django.utils.autoreload import autoreload_started, trigger_reload


class PortalConfig(AppConfig):
    name = "portal"

    def ready(self):
        # The development server also restarts when .env changes, so a new key is used at once.
        autoreload_started.connect(_watch_env)


def _watch_env(sender, **kwargs):
    sender.watch_dir(settings.ROOT_DIR, ".env")
    if settings.ENV_FILE.exists() and settings.ENV_FILE.stat().st_mtime != settings.ENV_SAVED:
        trigger_reload(settings.ENV_FILE)  # saved while the server was starting

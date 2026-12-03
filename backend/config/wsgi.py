import os
import sys
from pathlib import Path

# Hosts that start the app from the repository root (Vercel does) cannot find `config` and the apps without this.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from django.core.wsgi import get_wsgi_application  # noqa: E402

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
# Vercel looks for one of these names.
app = application

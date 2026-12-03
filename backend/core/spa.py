"""Serves the React app, and names the React pages the backend links to."""
from django.conf import settings
from django.http import HttpResponse
from django.utils.csp import CSP
from django.views.decorators.cache import never_cache
from django.views.decorators.csp import csp_override
from django.views.decorators.csrf import ensure_csrf_cookie

CHAT = "/sakhi"
LOGIN = "/me"
LEARN = "/learn"
NEW_CLAIM = "/claims/new"


def product(pk):
    return f"/products/{pk}"


def claim(pk):
    return f"/claims/{pk}"


CONTENT_POLICY = {
    "default-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:", "blob:", "https:"],
    "media-src": [CSP.SELF, "blob:"],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}


@never_cache
@ensure_csrf_cookie
@csp_override(CONTENT_POLICY)
def app_view(request, path=""):
    """Every address that is not the API or the admin belongs to React's router."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.is_file():
        return HttpResponse(
            "The React app is not built yet. Run: cd frontend && npm install && npm run build. "
            "While developing, run npm run dev and open http://localhost:5173.",
            status=503, content_type="text/plain")
    return HttpResponse(index.read_bytes())

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from core import spa
from portal.staff import admin_analytics_view
from portal.views import not_found


def moved(url, **kwargs):
    return RedirectView.as_view(url=url, query_string=True, **kwargs)


api_urls = [
    path("", include("portal.urls")),
    path("", include("accounts.urls")),
    path("", include("insurance.urls")),
    path("", include("claims.urls")),
    path("", include("assessment.urls")),
    path("", include("evals.urls")),
    path("chat/", include("chatbot.urls")),
    path("speech/", include("speech.urls")),
    re_path(r"^(?P<path>.*)$", not_found),
]

urlpatterns = [
    # The phone app uses /api/v1/, so old app versions keep working when /api changes. Listed first: links Django builds use /api/.
    path("api/v1/", include(api_urls)),
    path("api/", include(api_urls)),

    # MCP server for AI assistants, with OAuth 2.1 (mcpserver/)
    path("", include("mcpserver.urls")),

    # Staff
    path("admin/", admin_analytics_view, name="admin_analytics"),
    path("admin/apps/", admin.site.index, name="admin_app_list"),
    path("admin/", admin.site.urls),

    # Google sign-in. The account pages themselves are React.
    path("accounts/login/", moved("/me")),
    path("accounts/register/", moved("/register")),
    path("accounts/signup/", moved("/register")),
    path("accounts/dashboard/", moved("/me")),
    path("accounts/agents/", moved("/agents")),
    path("accounts/", include("allauth.socialaccount.urls")),
    path("accounts/", include("allauth.socialaccount.providers.google.urls")),
    path("accounts/", include("allauth.account.urls")),

    # Old addresses
    path("chatbot/", moved("/sakhi")),
    path("file-claim/", moved("/claims/new")),
    path("claims/file/", moved("/claims/new")),
    path("claims/detail/<int:pk>/", moved("/claims/%(pk)s")),
    path("products/product/<int:pk>/", moved("/products/%(pk)s")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns.append(re_path(r"^(?!api/|admin/|accounts/|static/|media/|o/|mcp|\.well-known/)(?P<path>.*)$", spa.app_view, name="app"))

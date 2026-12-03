from django.urls import include, path

from . import oauth, server

urlpatterns = [
    path("mcp", server.mcp_view, name="mcp"),
    path("mcp/", server.mcp_view),
    path(".well-known/oauth-protected-resource", oauth.protected_resource, name="oauth_protected_resource"),
    path(".well-known/oauth-protected-resource/mcp", oauth.protected_resource),
    path(".well-known/oauth-authorization-server", oauth.authorization_server, name="oauth_authorization_server"),
    path("o/register/", oauth.register, name="oauth_register"),
    path("o/", include("oauth2_provider.urls", namespace="oauth2_provider")),
]

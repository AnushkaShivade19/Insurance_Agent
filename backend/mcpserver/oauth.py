"""OAuth 2.1 for the MCP server, as the MCP authorization spec asks (2025-06-18).

django-oauth-toolkit is the authorization server: /o/authorize/ (with PKCE, S256 only) and /o/token/.
This module adds what MCP clients look for:
  /.well-known/oauth-protected-resource   RFC 9728: which server issues tokens for /mcp, and the scopes
  /.well-known/oauth-authorization-server RFC 8414: the endpoints, PKCE and grant types
  /o/register/                            RFC 7591 dynamic client registration, so a client such as Claude
                                          or the MCP Inspector can register itself, then send the user to log in.
"""
import json
from urllib.parse import urlparse

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from oauth2_provider.generators import generate_client_secret
from oauth2_provider.models import get_application_model

from core.ratelimit import is_limited

from .tools import SCOPES

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def base_url(request):
    return request.build_absolute_uri("/").rstrip("/")


def resource_url(request):
    return f"{base_url(request)}/mcp"


@require_GET
def protected_resource(request, **kwargs):
    return JsonResponse({
        "resource": resource_url(request),
        "authorization_servers": [base_url(request)],
        "scopes_supported": list(SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": "BimaSakhi insurance assistant",
    })


@require_GET
def authorization_server(request):
    base = base_url(request)
    return JsonResponse({
        "issuer": base,
        "authorization_endpoint": f"{base}/o/authorize/",
        "token_endpoint": f"{base}/o/token/",
        "registration_endpoint": f"{base}/o/register/",
        "revocation_endpoint": f"{base}/o/revoke_token/",
        "introspection_endpoint": f"{base}/o/introspect/",
        "scopes_supported": list(SCOPES),
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none", "client_secret_basic", "client_secret_post"],
    })


def _redirect_ok(uri):
    """https anywhere; plain http only back to this computer (desktop clients, the MCP Inspector)."""
    parts = urlparse(uri)
    if parts.fragment or not parts.netloc:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS | {"::1"})


def _error(code, description, status=400):
    return JsonResponse({"error": code, "error_description": description}, status=status)


@csrf_exempt
@require_POST
def register(request):
    if is_limited(request, "oauth_register", 10):
        return _error("slow_down", "Too many registrations. Try again in a minute.", 429)
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        return _error("invalid_client_metadata", "The body must be JSON.")
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(isinstance(u, str) and _redirect_ok(u) for u in uris):
        return _error("invalid_redirect_uri", "Give redirect_uris: https, or http to localhost only.")
    method = body.get("token_endpoint_auth_method", "none")
    if method not in ("none", "client_secret_basic", "client_secret_post"):
        return _error("invalid_client_metadata", "Unsupported token_endpoint_auth_method.")
    grants = body.get("grant_types") or ["authorization_code", "refresh_token"]
    if not set(grants) <= {"authorization_code", "refresh_token"}:
        return _error("invalid_client_metadata", "Only authorization_code and refresh_token are allowed.")

    Application = get_application_model()
    secret = generate_client_secret() if method != "none" else ""
    app = Application(
        name=str(body.get("client_name") or "MCP client")[:100],
        client_type=Application.CLIENT_CONFIDENTIAL if secret else Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris=" ".join(uris),
        skip_authorization=False,  # the user always sees what the client asks for
        algorithm="",
    )
    if secret:
        app.client_secret = secret  # hashed on save; this response is the only time it is shown
    app.save()
    found = {
        "client_id": app.client_id, "client_id_issued_at": int(app.created.timestamp()), "client_name": app.name,
        "redirect_uris": uris, "grant_types": grants, "response_types": ["code"], "token_endpoint_auth_method": method,
        "scope": " ".join(SCOPES),
    }
    if secret:
        found.update(client_secret=secret, client_secret_expires_at=0)
    return JsonResponse(found, status=201)

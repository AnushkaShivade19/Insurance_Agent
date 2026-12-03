"""The MCP endpoint: Streamable HTTP transport, stateless, JSON responses (no SSE), so it runs on serverless hosts.

POST /mcp with a JSON-RPC message and `Authorization: Bearer <OAuth access token>`.
Supported: initialize, notifications/*, ping, tools/list, tools/call. Batches are refused (removed in 2025-06-18).
Without a valid token the answer is 401 with WWW-Authenticate pointing at the protected-resource metadata, so a client
can discover the authorization server, register, and send the user through OAuth with PKCE.
"""
import json
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from oauth2_provider.oauth2_backends import get_oauthlib_core

from core.ratelimit import is_limited
from core.rbac import can

from .oauth import base_url
from .tools import BY_NAME, TOOLS

logger = logging.getLogger(__name__)

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "bimasakhi", "title": "BimaSakhi insurance assistant", "version": "1.0.0"}
INSTRUCTIONS = ("BimaSakhi answers questions about Indian insurance from real policy documents in 23 languages. "
                "Use search_insurance_documents or get_policy for facts with sources, ask_sakhi for a full answer, "
                "and my_policies / my_claims for the signed-in user's own data.")


def _rpc_error(request_id, code, message, status=200):
    return JsonResponse({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}, status=status)


def _result(request_id, result):
    return JsonResponse({"jsonrpc": "2.0", "id": request_id, "result": result})


def _unauthorized(request, error="invalid_token", scope=""):
    status = 403 if error == "insufficient_scope" else 401
    header = f'Bearer resource_metadata="{base_url(request)}/.well-known/oauth-protected-resource"'
    if error != "missing":
        header += f', error="{error}"'
    if scope:
        header += f', scope="{scope}"'
    response = JsonResponse({"error": error}, status=status)
    response["WWW-Authenticate"] = header
    return response


def _origin_ok(request):
    """Browsers send Origin: only this site's own pages may call /mcp from a browser (DNS rebinding)."""
    origin = request.headers.get("Origin")
    return not origin or origin.rstrip("/") == base_url(request) or origin in settings.CSRF_TRUSTED_ORIGINS


def _token(request):
    """(user, scopes) for a valid bearer token, or None."""
    if not request.headers.get("Authorization", "").startswith("Bearer "):
        return None
    valid, found = get_oauthlib_core().verify_request(request, scopes=[])
    if not valid or not found.user or not found.user.is_active:
        return None
    return found.user, set(found.access_token.scope.split())


def _call(request_id, params, user, scopes, request):
    tool = BY_NAME.get(params.get("name"))
    if tool is None or (tool.permission and not can(user, tool.permission)):
        # A tool the user's roles do not allow: the same answer as a tool that does not exist.
        return _rpc_error(request_id, -32602, f"Unknown tool: {params.get('name')}")
    if tool.scope not in scopes:
        return _unauthorized(request, "insufficient_scope", tool.scope)
    args = params.get("arguments") or {}
    missing = [name for name in tool.input_schema.get("required", []) if name not in args]
    if not isinstance(args, dict) or missing:
        return _rpc_error(request_id, -32602, f"Missing arguments: {', '.join(missing)}")
    try:
        data = tool.run(user, args)
    except LookupError as error:
        return _result(request_id, {"content": [{"type": "text", "text": str(error)}], "isError": True})
    except Exception:
        logger.exception("MCP tool %s failed", tool.name)
        return _result(request_id, {"content": [{"type": "text", "text": "The tool failed. Try again later."}], "isError": True})
    text = json.dumps(data, ensure_ascii=False, default=str)
    return _result(request_id, {"content": [{"type": "text", "text": text}],
                                "structuredContent": json.loads(text), "isError": False})


@csrf_exempt
def mcp_view(request):
    if request.method != "POST":
        response = HttpResponse(status=405)  # stateless: no server-sent event stream and no sessions to end
        response["Allow"] = "POST"
        return response
    if not _origin_ok(request):
        return JsonResponse({"error": "origin not allowed"}, status=403)
    auth = _token(request)
    if auth is None:
        missing = not request.headers.get("Authorization")
        return _unauthorized(request, "missing" if missing else "invalid_token")
    user, scopes = auth
    if is_limited(request, f"mcp:{user.pk}", settings.MCP_RATE_LIMIT_PER_MINUTE):
        return _rpc_error(None, -32000, "Rate limited. Try again in a minute.", status=429)
    try:
        message = json.loads(request.body)
    except ValueError:
        return _rpc_error(None, -32700, "Parse error", status=400)
    if isinstance(message, list):
        return _rpc_error(None, -32600, "Batches are not supported", status=400)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return _rpc_error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid request", status=400)

    method, request_id, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:  # a notification (initialized, cancelled): nothing to answer
        return HttpResponse(status=202)
    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(request_id, {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": [t.describe() for t in TOOLS if t.allowed(user, scopes)]})
    if method == "tools/call":
        return _call(request_id, params, user, scopes, request)
    return _rpc_error(request_id, -32601, f"Method not found: {method}")

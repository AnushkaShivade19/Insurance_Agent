"""Requests from the BimaSakhi phone app.

The app sends the header X-BimaSakhi-Client on every request, and "Authorization: Token <key>" once signed in.
A web page on another site cannot send a custom header to this server (that would need CORS, which is off),
so a request that carries it cannot be a forged form post, and the CSRF check is not needed for it.
"""
from django.conf import settings
from django.http import JsonResponse

CLIENT_HEADER = "HTTP_X_BIMASAKHI_CLIENT"
TOKEN_PREFIX = "Token "


def is_app(request):
    return bool(request.META.get(CLIENT_HEADER))


def _token_user(key):
    from rest_framework.authtoken.models import Token
    token = Token.objects.select_related("user").filter(key=key).first()
    return token.user if token and token.user.is_active else None


class AppClientMiddleware:
    """After AuthenticationMiddleware: the app's token decides who is signed in, and CSRF is skipped for the app."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.META.get("HTTP_ORIGIN", "")
        dev_preview = settings.DEBUG and origin in settings.APP_DEV_ORIGINS
        if dev_preview and request.method == "OPTIONS":
            return self._allow(JsonResponse({}), origin)
        response = self._handle(request)
        return self._allow(response, origin) if dev_preview else response

    @staticmethod
    def _allow(response, origin):
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-BimaSakhi-Client, X-BimaSakhi-Conversation"
        response["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        response["Vary"] = "Origin"
        return response

    def _handle(self, request):
        if is_app(request):
            request._dont_enforce_csrf_checks = True
            header = request.META.get("HTTP_AUTHORIZATION", "")
            if header.startswith(TOKEN_PREFIX):
                user = _token_user(header[len(TOKEN_PREFIX):].strip())
                if user is None:
                    return JsonResponse({"error": "Please log in again."}, status=401)
                request.user = user
        return self.get_response(request)


def issue_token(user):
    from rest_framework.authtoken.models import Token
    return Token.objects.get_or_create(user=user)[0].key


def revoke_token(user):
    from rest_framework.authtoken.models import Token
    Token.objects.filter(user=user).delete()

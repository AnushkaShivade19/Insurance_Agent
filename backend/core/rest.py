"""REST framework hooks. Kept apart from the views: DRF imports this while it is still loading."""
from rest_framework import authentication


class SessionAuthentication(authentication.SessionAuthentication):
    """Checks CSRF for guests too (DRF only does it for signed-in users), and answers 401 rather than 403."""

    def authenticate(self, request):
        self.enforce_csrf(request)
        user = getattr(request._request, "user", None)
        return (user, None) if user and user.is_active else None

    def authenticate_header(self, request):
        return "Session"


def exception_handler(error, context):
    """One error shape for the app: {"error": text, "fields": {name: text}}."""
    from rest_framework.views import exception_handler as default_handler

    response = default_handler(error, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and "detail" in data:
        response.data = {"error": str(data["detail"])}
    elif isinstance(data, dict):
        fields = {k: str(v[0] if isinstance(v, list) and v else v) for k, v in data.items()}
        general = fields.pop("non_field_errors", "")
        response.data = {"error": general or next(iter(fields.values()), ""), "fields": fields}
    else:
        response.data = {"error": str(data[0] if isinstance(data, list) and data else data)}
    return response

"""Who may do what: roles are Django groups, each role grants named permissions.

    customer        everyone who is logged in: their own policies and claims
    agent           an insurance agent: the customers and requests assigned to the field
    claims_officer  reviews claims and their documents
    analyst         reads the chat quality data (evals, traces) and the analytics
    admin           everything (superusers are always admin)

Grant a role with `manage.py grant_role <username> <role>`. Code asks `can(user, "claims.review")`,
API views use `Allowed("claims.review")`, and the MCP server lists only the tools a user's roles allow.
"""
from rest_framework.permissions import BasePermission

ROLES = {
    "customer": {"policies.view_own", "policies.change_own", "claims.file_own", "chat.use"},
    "agent": {"customers.view", "requests.view", "chat.use"},
    "claims_officer": {"claims.view_all", "claims.review", "chat.use"},
    "analyst": {"evals.view", "analytics.view", "chat.use"},
    "admin": {"*"},
}
STAFF_ROLES = ("agent", "claims_officer", "analyst", "admin")


def roles_of(user):
    """The roles a user holds. Anyone logged in is a customer."""
    if user is None or not getattr(user, "is_authenticated", False):
        return set()
    found = {"customer"} | set(user.groups.filter(name__in=ROLES).values_list("name", flat=True))
    if user.is_superuser:
        found.add("admin")
    return found


def permissions_of(user):
    granted = set()
    for role in roles_of(user):
        granted |= ROLES[role]
    return granted


def can(user, permission):
    granted = permissions_of(user)
    return "*" in granted or permission in granted


def Allowed(permission):
    """A DRF permission class for one named permission: `permission_classes = [Allowed("evals.view")]`."""

    class _Allowed(BasePermission):
        message = "You do not have the role this needs."

        def has_permission(self, request, view):
            return can(request.user, permission)

    _Allowed.__name__ = f"Allowed_{permission.replace('.', '_')}"
    return _Allowed

from rest_framework.exceptions import Throttled
from rest_framework.views import APIView

from claims import views as claim_views
from core.languages import normalize
from core.ratelimit import is_limited

from . import engine as assess


class AssessmentView(APIView):
    """The customer asks for a first opinion on their own claim."""
    def post(self, request, claim_id):
        claim = claim_views.own_claim(request, claim_id)
        if not claim.is_editable:
            return claim_views.detail(request, claim, error="This claim is already submitted.")
        if is_limited(request, "assess", 6):
            raise Throttled(detail="Too many checks. Please wait a minute.")
        if request.data.get("consent") is True:
            assess.give_consent(claim)
        assess.assess(claim, normalize(request.GET.get("lang") or request.session.get("language")))
        return claim_views.detail(request, claim)

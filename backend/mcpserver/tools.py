"""The tools BimaSakhi offers to AI assistants over MCP.

Each tool needs an OAuth scope (what the user allowed the client to do) AND, for staff tools, a role
(what the user may do at all, core/rbac.py). A tool is listed only when both allow it, and it always acts as the
token's user: no tool takes a user id, so a client can never read someone else's data.
"""
from dataclasses import dataclass
from typing import Callable

from django.conf import settings

from chatbot.agent import search
from chatbot.agent.tools import ToolContext
from chatbot.models import Conversation
from claims.models import Claim
from claims.serializers import ClaimSummarySerializer
from core.languages import normalize
from core.rbac import can
from evals import services as evals
from insurance import catalog
from insurance.models import Policy
from insurance.serializers import PolicySerializer

SCOPES = settings.OAUTH2_PROVIDER["SCOPES"]  # one list, in config/settings.py
PRODUCT_TYPES = ["HEALTH", "LIFE", "VEHICLE", "CROP", "PROPERTY", "LIVESTOCK"]
LANGUAGE = {"type": "string", "description": "Two-letter language code, such as en, hi, mr, ta. Default en."}
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


@dataclass
class Tool:
    name: str
    title: str
    description: str
    scope: str
    permission: str  # core.rbac permission, "" when any logged-in user may
    input_schema: dict
    run: Callable
    annotations: dict = None

    def allowed(self, user, scopes):
        return self.scope in scopes and (not self.permission or can(user, self.permission))

    def describe(self):
        return {"name": self.name, "title": self.title, "description": self.description,
                "inputSchema": self.input_schema, "annotations": {"title": self.title, **(self.annotations or READ_ONLY)}}


def _schema(properties=None, required=()):
    return {"type": "object", "properties": properties or {}, "required": list(required), "additionalProperties": False}


# ---------------------------------------------------------------- handlers
def search_documents(user, args):
    rows = search.documents(ToolContext(), str(args["query"])[:500], args.get("product_type") or "",
                            args.get("insurer") or "", limit=min(int(args.get("limit") or 5), 10))
    if rows is None:
        return {"results": [], "note": f"No document from {args.get('insurer')} in the library."}
    return {"results": rows}


def list_policies(user, args):
    language, kind = normalize(args.get("language")), args.get("product_type") or ""
    rows = []
    for policy in catalog.policies():
        if kind and policy["product_type"] != kind:
            continue
        text = catalog.summary(policy["id"], language)
        shown = catalog.named(policy, language)
        rows.append({"id": policy["id"], "name": shown["name"], "insurer": shown["insurer"], "name_en": policy["name"],
                     "product_type": policy["product_type"], "summary": text["summary"] if text else ""})
    return {"policies": rows}


def get_policy(user, args):
    policy = catalog.find(str(args["policy_id"]))
    if policy is None:
        raise LookupError("No policy with that id. Use list_policies to find one.")
    language = normalize(args.get("language"))
    return {**catalog.named(policy, language), "text": catalog.summary(policy["id"], language)}


def ask_sakhi(user, args):
    """The whole RAG agent, with its guardrails, cache and trace, as this user."""
    from chatbot import services as chat

    language = normalize(args.get("language"))
    conversation = Conversation.objects.create(user=user, language=language)
    final = {}
    for event in chat.run_turn(conversation, user, str(args["question"])[:1500], language, channel="mcp"):
        if event["type"] == "final":
            final = event
    return {"answer": final.get("text", ""), "language": final.get("language", language), "intent": final.get("intent", ""),
            "sources": final.get("sources", []), "cards": [c["type"] for c in final.get("cards", [])]}


def my_policies(user, args):
    policies = Policy.objects.filter(user=user).select_related("product").order_by("expiry_date")
    return {"policies": PolicySerializer(policies, many=True, context={"language": normalize(args.get("language"))}).data}


def my_claims(user, args):
    claims = Claim.objects.filter(policy__user=user).select_related("policy__product").order_by("-date_filed")[:50]
    return {"claims": ClaimSummarySerializer(claims, many=True).data}


def claims_for_review(user, args):
    status = args.get("status") or ""
    claims = Claim.objects.filter(status__in=[status] if status else Claim.ACTIONABLE)
    claims = claims.select_related("policy__product").order_by("date_filed")[:min(int(args.get("limit") or 20), 100)]
    # No customer names or contact details: the reviewer opens the claim in the admin for those.
    return {"claims": ClaimSummarySerializer(claims, many=True).data}


def chat_quality(user, args):
    return evals.summary(max(1, min(int(args.get("days") or 7), 90)))


TOOLS = [
    Tool("search_insurance_documents", "Search policy documents",
         "Search the library of real Indian insurance documents (wordings, brochures, government scheme rules). "
         "Returns passages with insurer, document, page and link.",
         "knowledge:read", "", _schema({
             "query": {"type": "string", "description": "What to look for, in English"},
             "product_type": {"type": "string", "enum": PRODUCT_TYPES},
             "insurer": {"type": "string", "description": "Only this insurer's documents"},
             "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]), search_documents),
    Tool("list_policies", "List real policies",
         "Real policies of insurers and government schemes, with a one-line plain summary in the language asked for.",
         "knowledge:read", "", _schema({"product_type": {"type": "string", "enum": PRODUCT_TYPES}, "language": LANGUAGE}),
         list_policies),
    Tool("get_policy", "Read one policy",
         "A policy's plain summary (what it pays for, what it does not, who can buy) and its original documents.",
         "knowledge:read", "", _schema({"policy_id": {"type": "string"}, "language": LANGUAGE}, ["policy_id"]), get_policy),
    Tool("ask_sakhi", "Ask Sakhi",
         "Ask BimaSakhi, the insurance assistant, a question in any of 23 Indian languages. She searches the documents "
         "and the user's own policies and answers with sources. Changes to policies are never made through this tool.",
         "chat", "chat.use", _schema({"question": {"type": "string"}, "language": LANGUAGE}, ["question"]), ask_sakhi,
         {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}),
    Tool("my_policies", "My policies", "The user's own policies: cover, dates, days left, renewal and nominee.",
         "policies:read", "policies.view_own", _schema({"language": LANGUAGE}), my_policies),
    Tool("my_claims", "My claims", "The user's own claims and their status.",
         "claims:read", "claims.file_own", _schema(), my_claims),
    Tool("claims_for_review", "Claims to review", "Claims waiting for a claims officer (claims officers only).",
         "claims:review", "claims.review", _schema({
             "status": {"type": "string", "enum": ["FILED", "IN_REVIEW", "MORE_INFO"]},
             "limit": {"type": "integer", "minimum": 1, "maximum": 100}}), claims_for_review),
    Tool("chat_quality_report", "Chat quality report",
         "How well Sakhi answered in the last days: latency, tokens, cache hit rate, guardrail flags, judge scores, "
         "feedback, per model and per intent (analysts only).",
         "evals:read", "evals.view", _schema({"days": {"type": "integer", "minimum": 1, "maximum": 90}}), chat_quality),
]
BY_NAME = {tool.name: tool for tool in TOOLS}

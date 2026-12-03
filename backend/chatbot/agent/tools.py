"""Tools the agent may call.

Each tool is a closure over the request's user. The model never passes a user id, so a prompt
cannot make it read or change someone else's data. No tool can submit a claim.

Tools that change something (apply, renew, nominee) first return CONFIRM_FIRST and remember the exact change.
They act only when called again in the next turn with confirmed=true and the same change, so the customer
always hears what will happen and says yes before it does.
"""
import json
from datetime import timedelta
from dataclasses import dataclass, field
from typing import Literal, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from accounts.models import Agent
from claims import services as claims
from core import spa
from insurance import services as policies
from insurance.models import InsuranceProduct
from insurance.recommend import recommend

from . import search

ProductType = Literal["HEALTH", "LIFE", "VEHICLE", "CROP", "PROPERTY", "LIVESTOCK"]


@dataclass
class ToolContext:
    """Who is asking, plus the cards collected for the page while tools run."""
    user: object = None
    language: str = "en"
    last_intent: str = ""
    user_text: str = ""  # the message being answered
    pending: dict = None      # the change the customer was asked to confirm in the last answer
    pending_out: dict = None  # the change this answer asks them to confirm
    cards: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    cache: str = "skip"       # semantic cache: skip, hit or miss (chatbot/cache.py)
    cache_vector: list = None
    cache_query: str = ""
    cache_product_type: str = ""
    cache_similarity: float = 0.0

    @property
    def logged_in(self):
        return self.user is not None and self.user.is_authenticated

    def add_card(self, kind, data):
        """A later card of the same kind replaces the earlier one."""
        self.cards = [c for c in self.cards if c["type"] != kind] + [{"type": kind, "data": data}]


def _json(data):
    return json.dumps(data, ensure_ascii=False, default=str)


# ---------------------------------------------------------------- argument schemas
class SearchArgs(BaseModel):
    query: str = Field(description="A complete search query in English")
    product_type: Optional[ProductType] = Field(None, description="Limit to one kind of insurance, if known")


class PolicySearchArgs(BaseModel):
    query: str = Field(description="What to look for, in the words a policy uses: intimation for reporting a loss, waiting period, exclusion, "
                                   "sum insured, indemnity. In English, without the insurer's name")
    product_type: Optional[ProductType] = Field(None, description="Kind of insurance, if known")
    insurer: Optional[str] = Field(None, description="Only if the customer named an insurer or a government scheme's publisher")


class RecommendArgs(BaseModel):
    age: int = Field(ge=0, le=120, description="Age in years")
    occupation: str = Field(description="Main occupation, in English")
    annual_income: Optional[float] = Field(None, description="Yearly family income in rupees. 2 lakh is 200000")
    owns_vehicle: Optional[bool] = None
    owns_livestock: Optional[bool] = None
    has_dependents: Optional[bool] = Field(None, description="Does the family depend on their income? Only if the customer said so")
    need: Optional[ProductType] = Field(None, description="Kind of cover they asked for, if any")


class ClaimProcessArgs(BaseModel):
    product_type: ProductType


class ClaimDetailsArgs(BaseModel):
    product_type: Optional[ProductType] = Field(None, description="What was lost: crops are CROP, cattle are LIVESTOCK, "
                                                                  "a house is PROPERTY, illness is HEALTH, a death is LIFE")
    policy_number: Optional[str] = Field(None, description="Only if the customer chose between several policies")
    claim_id: Optional[int] = Field(None, description="For a claim already open in the context")
    incident_date: Optional[str] = Field(None, description="YYYY-MM-DD, only if the customer said when")
    amount: Optional[float] = Field(None, description="Amount claimed in rupees, only if the customer said it")
    description: Optional[str] = Field(None, description="What happened, in the customer's own words. Do not add details")


class ClaimIdArgs(BaseModel):
    claim_id: int


class AgentArgs(BaseModel):
    city: Optional[str] = Field(None, description="City or district, in English")
    language: Optional[str] = Field(None, description="Language the customer wants, in English")


class NoArgs(BaseModel):
    pass


Confirmed = Field(False, description="True only when the customer has just said yes to exactly this change")


class ApplyArgs(BaseModel):
    product_id: Optional[int] = Field(None, description="Id of one of this site's plans, from recommend_policies or the context")
    plan_name: Optional[str] = Field(None, description="Name of this site's plan, if the id is unknown")
    confirmed: bool = Confirmed


class RenewArgs(BaseModel):
    policy_number: Optional[str] = Field(None, description="The customer's policy number, if they said it")
    product_type: Optional[ProductType] = Field(None, description="Kind of insurance, if they named it instead")
    confirmed: bool = Confirmed


class NomineeArgs(BaseModel):
    name: str = Field(description="The new nominee's full name")
    relation: str = Field(description="Spouse, Son, Daughter, Father, Mother, Brother, Sister or Other")
    age: int = Field(description="The nominee's age in years")
    policy_number: Optional[str] = Field(None, description="The customer's policy number, if they said it")
    product_type: Optional[ProductType] = Field(None, description="Kind of insurance, if they named it instead")
    confirmed: bool = Confirmed


# ---------------------------------------------------------------- tools
def build_tools(ctx, intent=""):
    """Only the tools this intent and login state need."""

    def search_knowledge(query, product_type=None):
        rows = search.site(ctx, query, product_type)
        if not rows:
            return "NO_RELEVANT_RESULTS on this site. Now call search_policies."
        return _json(rows) + "\nIf this does not answer the question, call search_policies before you say you do not know."

    def search_policies(query, product_type=None, insurer=None):
        rows = search.documents(ctx, query, product_type, insurer)
        if rows is None:
            return f"NO_DOCUMENTS from {insurer}. Publishers: " + ", ".join(search.publishers(product_type))
        return _json(rows) if rows else "NO_RELEVANT_RESULTS. Try once with different words."

    def recommend_policies(age, occupation, annual_income=None, owns_vehicle=None,
                           owns_livestock=None, has_dependents=None, need=None):
        if age < 18:
            return "The customer is under 18, so a parent or guardian must buy the policy."
        results = recommend(age, occupation, annual_income, owns_vehicle, owns_livestock, has_dependents, need or "")
        if not results:
            return "No active plan fits this profile. Offer a local agent."
        ctx.add_card("policies", [
            {**r, "url": spa.product(r["id"])} for r in results])
        return _json(results)

    def get_claim_process(product_type):
        process = claims.process_for(product_type, ctx.language)
        process["label"] = dict(InsuranceProduct.POLICY_TYPE_CHOICES)[product_type]
        ctx.add_card("claim_process", process)
        if not ctx.logged_in:
            ctx.add_card("login", {"url": f"{spa.LOGIN}?next={spa.CHAT}"})
        return _json(process)

    def _claim_result(claim):
        state = claims.checklist(claim, ctx.language)
        ctx.add_card("claim_checklist", state)
        return _json({k: state[k] for k in (
            "claim_id", "policy_number", "product", "status", "amount", "incident_date",
            "missing_details", "missing_documents", "ready")})

    def save_claim_details(product_type=None, policy_number=None, claim_id=None, incident_date=None, amount=None, description=None):
        try:
            if not claim_id:
                policy = claims.find_policy(ctx.user, policy_number, product_type)
                policy_number = policy.policy_number
                started = claims.claims_for(ctx.user).filter(policy=policy, status="DRAFT").first()
                if started is None and not (incident_date or amount or description):
                    return "NOTHING_SAVED_YET. " + get_claim_process(policy.product.product_type)
                if not description and not (started and started.description) and len(ctx.user_text) >= 15:
                    description = ctx.user_text  # the customer's own words
            claim = claims.save_draft(ctx.user, policy_number, claim_id, incident_date, amount, description)
        except claims.ClaimError as error:
            if amount is None:
                return f"NOT_SAVED: {error}"
            try:  # keep the rest when only the amount is wrong
                claim = claims.save_draft(ctx.user, policy_number, claim_id, incident_date, None, description)
            except claims.ClaimError as other:
                return f"NOT_SAVED: {other}"
            return f"AMOUNT_NOT_SAVED: {error} The other details are saved. " + _claim_result(claim)
        return _claim_result(claim)

    def assess_claim(claim_id):
        claim = claims.claims_for(ctx.user).filter(pk=claim_id).first()
        if claim is None:
            return "This customer has no such claim."
        if not claim.is_editable:
            return "This claim is already submitted. A person is deciding it."
        from assessment import engine as assess
        result = assess.assess(claim, ctx.language)
        _claim_result(claim)  # the card shows the opinion
        return _json({
            "first_opinion": result.get_verdict_display(), "summary": result.summary, "missing": result.missing,
            "problems": [c for c in result.checks if c["status"] != "pass"], "clauses": result.clauses,
            "estimate_up_to": result.estimate, "documents_may_be_read": bool(claim.ai_consent_at),
            "note": "Advice only. A person decides. Never say approved, rejected or will be paid."})

    def get_claim_checklist(claim_id):
        claim = claims.claims_for(ctx.user).filter(pk=claim_id).first()
        return _claim_result(claim) if claim else "This customer has no such claim."

    def get_claims():
        found = list(claims.claims_for(ctx.user)[:5])
        if not found:
            return "This customer has no claims."
        rows = [{
            "claim_id": c.pk, "policy_number": c.policy.policy_number, "product": c.policy.product.name,
            "status": c.status, "status_label": c.get_status_display(), "amount": c.claim_amount,
            "submitted": c.submitted_at.date() if c.submitted_at else None,
            "note_from_team": c.admin_note, "url": spa.claim(c.pk),
        } for c in found]
        ctx.add_card("claims", json.loads(_json(rows)))
        return _json(rows)

    def find_agents(city=None, language=None):
        agents = Agent.objects.filter(is_verified=True, is_active=True)
        nearby = agents.filter(location__icontains=city) if city else agents
        if language and nearby.filter(languages__icontains=language).exists():
            nearby = nearby.filter(languages__icontains=language)
        note = ""
        if city and not nearby.exists():
            nearby, note = agents, f"No agent in {city}. These are in other places."
        rows = [{
            "name": a.name, "location": f"{a.location}, {a.state}", "languages": a.languages,
            "specialization": a.specialization, "phone": a.phone_number,
        } for a in nearby.order_by("-rating")[:3]]
        if not rows:
            return "No agents are available right now."
        ctx.add_card("agents", rows)
        return _json({"note": note, "agents": rows})

    # ------------------------------------------------ the customer's own policies
    def _policy_rows():
        rows = [{
            "id": p.pk, "policy_number": p.policy_number, "product": p.product.name, "product_type": p.product.product_type,
            "status": p.status, "status_label": p.get_status_display(), "expiry_date": p.expiry_date,
            "days_left": policies.days_left(p), "can_renew": policies.can_renew(p),
            "renewal_opens": p.expiry_date - timedelta(days=policies.RENEW_WINDOW_DAYS), "sum_assured": p.sum_assured,
            "premium": p.premium_amount, "nominee": f"{p.nominee_name} ({p.nominee_relation}, {p.nominee_age})",
        } for p in ctx.user.policies.exclude(status="CANCELLED").select_related("product").order_by("expiry_date")]
        ctx.add_card("my_policies", json.loads(_json(rows)))
        return rows

    def my_policies():
        rows = _policy_rows()
        return _json(rows) if rows else "This customer has no policies yet."

    def _confirm(action, confirmed, question):
        """Act only on a yes to this exact change; otherwise remember it and ask."""
        if confirmed and ctx.pending == action:
            return True, ""
        ctx.pending_out = action
        return False, ("CONFIRM_FIRST. Nothing is done yet. Ask the customer exactly this, in their language, and wait: "
                       f'"{question} Shall I go ahead?" When they say yes, call this tool again with the same values and confirmed=true.')

    def apply_for_policy(product_id=None, plan_name=None, confirmed=False):
        try:
            plan = policies.product(product_id, plan_name)
            policies.check_apply(ctx.user, plan)  # say no before asking for a yes
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        go, ask = _confirm({"do": "apply", "product": plan.pk}, confirmed,
                           f"Apply for {plan.name}, premium ₹{plan.base_premium:,.0f} a year?")
        if not go:
            return ask
        try:
            made = policies.apply_for(ctx.user, plan)
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        _policy_rows()
        return f"DONE: application {made.policy_number} for {plan.name} is sent. Our team checks it and calls them. Status PENDING_APPROVAL."

    def renew_policy(policy_number=None, product_type=None, confirmed=False):
        try:
            policy = policies.find(ctx.user, policy_number, product_type)
            policies.check_renew(ctx.user, policy)  # say no before asking for a yes
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        go, ask = _confirm({"do": "renew", "policy": policy.pk}, confirmed,
                           f"Renew {policy.product.name} ({policy.policy_number}) for one more year from "
                           f"{policy.expiry_date:%d %b %Y}, premium ₹{policy.premium_amount:,.0f}?")
        if not go:
            return ask
        try:
            made = policies.renew(ctx.user, policy)
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        _policy_rows()
        return f"DONE: renewal {made.policy_number} is requested, from {made.start_date} to {made.expiry_date}. Our team approves it."

    def change_nominee(name, relation, age, policy_number=None, product_type=None, confirmed=False):
        try:
            policy = policies.find(ctx.user, policy_number, product_type)
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        clean = " ".join(str(name).split()).title()
        action = {"do": "nominee", "policy": policy.pk, "name": clean.lower(), "relation": str(relation).strip().lower(), "age": int(age)}
        go, ask = _confirm(action, confirmed,
                           f"Make {clean} ({relation}, {age} years) the nominee of {policy.product.name} ({policy.policy_number})?")
        if not go:
            return ask
        try:
            policies.change_nominee(ctx.user, policy, clean, relation, age)
        except policies.PolicyError as error:
            return f"NOT_DONE: {error}"
        _policy_rows()
        return f"DONE: the nominee of {policy.policy_number} is now {clean}."

    def tool(function, description, schema=NoArgs):
        return StructuredTool.from_function(function, description=description, args_schema=schema)

    search_tool = tool(search_knowledge, "Search plans, FAQs, articles and claim guides.", SearchArgs)
    policies_tool = tool(
        search_policies,
        "Search real policy documents of insurers and government schemes (PMFBY, PMSBY, PMJJBY and others): which policies exist, "
        "what they cover and exclude, conditions, waiting periods, eligibility. Not sold on this site.", PolicySearchArgs)
    recommend_tool = tool(recommend_policies, "Find eligible plans. Needs age and occupation.", RecommendArgs)
    process_tool = tool(get_claim_process, "Steps and documents for one kind of claim.", ClaimProcessArgs)
    agents_tool = tool(find_agents, "Find verified local agents.", AgentArgs)
    assess_tool = tool(assess_claim, "First opinion on whether a claim is payable, with the clauses of the customer's own policy.", ClaimIdArgs)
    save_tools = [
        tool(save_claim_details, "Start, update or read a claim. Saves what is passed and returns what is still missing. "
             "Saying that something is saved is true only after this tool was called with it.", ClaimDetailsArgs),
        assess_tool,
    ] if ctx.logged_in else []
    read_tools = [
        tool(get_claim_checklist, "What a claim still needs.", ClaimIdArgs),
        tool(get_claims, "The customer's claims and their status."),
        assess_tool,
    ] if ctx.logged_in else []

    own_tools = [
        tool(my_policies, "The customer's policies: end dates, days left, whether they can renew, nominee."),
        tool(renew_policy, "Renew one of the customer's policies for a year. Asks for a yes first.", RenewArgs),
        tool(change_nominee, "Change the nominee of one of the customer's policies. Asks for a yes first.", NomineeArgs),
        tool(apply_for_policy, "Apply for one of this site's plans. Asks for a yes first.", ApplyArgs),
    ] if ctx.logged_in else []

    return {
        "CLAIM": [*save_tools, process_tool, search_tool, policies_tool],
        "CLAIM_STATUS": [*read_tools, search_tool],
        "RECOMMEND": [recommend_tool, policies_tool, *own_tools[3:]],
        "AGENT": [agents_tool],
        "POLICY": [*own_tools, search_tool, policies_tool, process_tool, agents_tool, *read_tools],
    }.get(intent, [search_tool, policies_tool, agents_tool])

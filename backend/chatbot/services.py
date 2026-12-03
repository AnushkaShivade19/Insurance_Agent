"""Runs one chat turn and stores it."""
import logging
import re
import time
import uuid

from django.conf import settings
from langchain_core.messages import AIMessage, HumanMessage

from core import languages, llm, telemetry
from core.app_client import is_app
from core.languages import normalize
from speech import services as speech

from . import cache as semantic_cache
from . import guardrails, traces
from .agent import confirm, fallback, strings
from .agent.tools import ToolContext, build_tools
from .models import Conversation, Message

logger = logging.getLogger(__name__)

SESSION_KEY = "conversation_id"
APP_HEADER = "HTTP_X_BIMASAKHI_CONVERSATION"


def _wanted_id(request):
    """The website keeps the conversation in its session. The phone app sends the id it was given."""
    if is_app(request):
        value = request.META.get(APP_HEADER, "")
        try:
            return str(uuid.UUID(value)) if value else None
        except ValueError:
            return None
    return request.session.get(SESSION_KEY)


STAGES = {"understand": "thinking", "retrieve": "searching", "agent": "thinking", "tools": "searching", "verify": "checking"}


def current_conversation(request):
    """The visitor's conversation, if there is one they may see."""
    user = request.user if request.user.is_authenticated else None
    conversation = Conversation.objects.filter(pk=_wanted_id(request)).first()
    if conversation and conversation.user_id in (None, user.pk if user else None):
        return conversation
    return None


def get_conversation(request):
    """The visitor's current conversation. A conversation never crosses from one account to another."""
    user = request.user if request.user.is_authenticated else None
    conversation = Conversation.objects.filter(pk=_wanted_id(request)).first()
    if conversation and conversation.user_id is None and user:
        conversation.user = user  # the visitor logged in part-way through
        conversation.save(update_fields=["user"])
    if conversation is None or conversation.user_id != (user.pk if user else None):
        conversation = Conversation.objects.create(
            user=user, language=normalize(request.session.get("language")))
        request.session[SESSION_KEY] = str(conversation.pk)
    return conversation


def reset_conversation(request):
    request.session.pop(SESSION_KEY, None)


def history(conversation):
    messages = list(conversation.messages.order_by("-created_at", "-id")[:settings.AGENT_HISTORY_MESSAGES])[::-1]
    while messages and messages[0].role != Message.Role.USER:
        messages.pop(0)
    # A translated turn keeps its English too, and the agent reads that.
    return [(HumanMessage if m.role == Message.Role.USER else AIMessage)((m.metadata or {}).get("english") or m.content)
            for m in messages]


_SENTENCE_END = re.compile(r"(?<=[.?!])\s+(?=[A-Z])")
_LINE = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+|#+\s*)?(.*)$")


def translate_answer(text, language):
    """Translate an English answer sentence by sentence, keeping its list markers. None if that failed."""
    parts = []
    for line in text.split("\n"):
        prefix, body = _LINE.match(line).groups()
        parts.append((prefix or "", [s for s in _SENTENCE_END.split(body.replace("**", "")) if s.strip()]))
    sentences = [s for _, found in parts for s in found]
    if not sentences:
        return text
    done = speech.translate_many(sentences, "en", language)
    if not done:
        return None
    answers = iter(done)
    return "\n".join(prefix + " ".join(next(answers) for _ in found) for prefix, found in parts)


def bridged(text, language):
    """True when the model should work in English and Bhashini should translate both ways."""
    chosen = languages.get(language)
    return not chosen.writes and languages.script_of(text) == chosen.script


def used_documents(rows, answer, language):
    """Only the policy documents the answer names. In other scripts a name may be spelled out, so all are kept."""
    text = answer.lower()

    def named(row):
        short = [word for word in re.findall(r"[A-Z]{4,}", row["title"])]  # PMFBY, PMSBY
        return row["insurer"].lower() in text or row["title"].lower() in text or any(word.lower() in text for word in short)

    return [row for row in rows if named(row)] or ([] if language == "en" else rows)


def run_turn(conversation, user, text, language, channel="web"):
    """Yield progress events, then one final event with the answer and its cards.

    Guardrails run first and last (guardrails.py), public answers may come from the semantic cache (cache.py),
    and every answer is stored with its trace: models, time, tokens, sources, checks (evals.TurnTrace)."""
    started = time.monotonic()
    wanted, english = language, None
    guard = guardrails.check_input(text)  # personal numbers go before any translator, model or database sees them
    text = guard.text
    if not guard.blocked and bridged(text, language):
        yield {"type": "status", "stage": "translating"}
        english = speech.translate(text, language, "en")
        if english:
            language = "en"
            if guardrails.injection(english):
                guard.blocked = True
                guard.flags.append("prompt_injection")
    ctx = ToolContext(user=user if user.is_authenticated else None, language=language, user_text=english or text)
    past = history(conversation)
    last = conversation.messages.filter(role=Message.Role.ASSISTANT).order_by("-created_at", "-id").first()
    ctx.last_intent = last.intent if last else ""
    ctx.pending = (last.metadata or {}).get("pending") if last else None
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=text,
                           metadata={"english": english} if english else {})
    question, text = text, english or text

    calls = telemetry.ModelCalls()
    evidence, search_query = [], ""
    checks = {"amount_retry": False, "fallback": False}
    answer, intent = "", ""
    decided = confirm.reply_to(text) if ctx.pending and ctx.logged_in and not guard.blocked else ""
    if guard.blocked:
        # An attempt to change the rules: refused in code, the model never sees it.
        answer, intent, ctx.language = strings.say(strings.GUARDED, wanted), "OUT_OF_SCOPE", wanted
    elif decided:
        # A yes or no to the change just read out: code does it, so nothing else can happen.
        answer = confirm.carry_out(ctx.user, ctx.pending) if decided == "yes" else confirm.CANCELLED
        intent = "POLICY"
        build_tools(ctx, "POLICY")[0].invoke({})  # show the policies as they are now
        if ctx.language != "en" and not english:
            answer = speech.translate(answer, "en", ctx.language) or answer
    elif llm.available():
        try:
            from .agent.graph import agent_graph
            state = {"messages": [*past, HumanMessage(text)], "ctx": ctx, "language": language}
            yield {"type": "status", "stage": "thinking"}
            config = {"recursion_limit": 30, "callbacks": [calls]}
            for update in agent_graph.stream(state, config, stream_mode="updates"):
                for node, values in update.items():
                    values = values or {}
                    answer = values.get("answer", answer)
                    intent = values.get("intent", intent)
                    search_query = values.get("search_query", search_query)
                    if node == "retrieve" and values.get("evidence"):
                        evidence.append(values["evidence"])
                    elif node == "tools":
                        evidence += [llm.text_of(m) for m in values.get("messages", [])]
                    elif node == "verify" and values.get("messages"):
                        checks["amount_retry"] = True  # an amount nobody supplied: sent back once
                    if node == "agent" and not answer:
                        yield {"type": "status", "stage": "searching"}
                    else:
                        yield {"type": "status", "stage": STAGES.get(node, "thinking")}
        except Exception:
            logger.exception("Agent failed, using the fallback")
            answer = ""
    if answer and ctx.cache != "hit":
        for card in [c for c in ctx.cards if c["type"] == "policy_documents"]:
            card["data"] = used_documents(card["data"], answer, ctx.language)
        ctx.cards = [c for c in ctx.cards if c["data"] or c["type"] != "policy_documents"]
    if not answer:
        answer, fallback_intent = fallback.answer(text, ctx)
        intent = intent or fallback_intent
        checks["fallback"] = True

    shown = guardrails.check_output(answer, strings.say(strings.GUARDED, ctx.language))
    answer, flags = shown.text, guard.flags + shown.flags
    cache_state = ctx.cache
    if (ctx.cache == "miss" and not ctx.logged_in and not checks["fallback"] and not shown.flags
            and intent in semantic_cache.ELIGIBLE):
        try:  # only guests' answers are saved, so a saved answer never holds anyone's own data
            semantic_cache.store(ctx.cache_query, ctx.cache_vector, ctx.language, intent, ctx.cache_product_type,
                                 answer, ctx.cards, ctx.sources)
            cache_state = "stored"
        except Exception:
            logger.exception("Could not save the answer in the semantic cache")

    metadata = {"sources": ctx.sources, "language": ctx.language, "cards": [c["type"] for c in ctx.cards]}
    if ctx.pending_out:
        metadata["pending"] = ctx.pending_out  # a yes in the next turn may do exactly this
    if english and ctx.language == "en":
        yield {"type": "status", "stage": "translating"}
        translated = translate_answer(answer, wanted)
        if translated:  # otherwise the customer gets the English answer
            metadata["english"], answer, ctx.language = answer, translated, wanted
            metadata["language"] = wanted
    if any(flag.startswith("pii:") for flag in guard.flags):
        answer = f"{answer}\n\n{strings.say(strings.PII_NOTE, ctx.language)}"
    message = Message.objects.create(
        conversation=conversation, role=Message.Role.ASSISTANT, content=answer, intent=intent, metadata=metadata,
    )
    conversation.language = ctx.language
    conversation.save(update_fields=["language", "updated_at"])
    traces.record(
        message, channel=channel, question=question, search_query=search_query or ctx.cache_query, language=ctx.language,
        intent=intent, logged_in=ctx.logged_in, latency_ms=round((time.monotonic() - started) * 1000), calls=calls,
        cache=cache_state, cache_similarity=ctx.cache_similarity, guardrails=flags, sources=ctx.sources,
        evidence="\n\n".join(evidence),
        checks={**checks, "retrieved": bool(evidence), "cited": bool(ctx.sources), "steps": len(calls.calls)})
    yield {
        "type": "final",
        "id": message.pk,
        "conversation": str(conversation.pk),
        "text": answer,
        "language": ctx.language,
        "intent": intent,
        "cards": ctx.cards,
        "sources": ctx.sources if intent == "INFO" else [],
        "suggestions": strings.next_questions(intent, ctx.language),
    }

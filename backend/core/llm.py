"""The language model, through LiteLLM, so the provider is decided by the API key (see core/providers.py)."""
import os
import re
import time
from functools import lru_cache

from django.conf import settings

from .providers import PROVIDERS

WAIT_SECONDS = 9  # before asking a rate-limited model once more

# Read when LiteLLM is imported: no second look at .env, and no download of its price list.
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

MAX_REPLY_TOKENS = 1000  # Groq counts this against the per-minute limit


def models(role):
    """[(model, key)] for "agent", "router", "backup" or "vision", best first. One entry per usable provider."""
    chosen = {"agent": settings.LLM_AGENT_MODEL, "router": settings.LLM_ROUTER_MODEL}.get(role, "")
    found = []
    if chosen:
        name = chosen.split("/")[0]
        if name in settings.LLM_KEYS:
            found.append((chosen, settings.LLM_KEYS[name]))
    for name, key in settings.LLM_KEYS.items():
        model = getattr(PROVIDERS.get(name), role, "")
        if model and (model, key) not in found:
            found.append((model, key))
    return found


def available():
    return bool(models("agent") and models("router"))


# A model that timed out or whose service is down is tried last for a while, so no answer waits on it twice.
# A per-minute rate limit is not counted: it clears in seconds, and _patient waits for the best model instead.
COOLDOWN_SECONDS = {"Timeout": 120, "APITimeoutError": 120, "ServiceUnavailableError": 90,
                    "APIConnectionError": 90, "InternalServerError": 60}


def _down_key(model):
    return f"llm-down:{model}"


def _limited_key(model):
    return f"llm-limited:{model}"


def retry_after(error):
    """Seconds the provider asked us to wait after a rate limit, or None. Groq says "try again in 1m2.5s"."""
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    try:
        if headers.get("retry-after"):
            return float(headers["retry-after"])
    except (TypeError, ValueError):
        pass
    found = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", str(error))
    if found:
        return int(found.group(1) or 0) * 60 + float(found.group(2))
    return None


def healthy_first(entries):
    """The same models: those that failed a moment ago last (a circuit breaker), rate-limited ones just before them."""
    from django.core.cache import cache

    keys = [_down_key(model) for model, _ in entries] + [_limited_key(model) for model, _ in entries]
    found = cache.get_many(keys)
    return sorted(entries, key=lambda entry: (_down_key(entry[0]) in found, _limited_key(entry[0]) in found))


def _health(model):
    from langchain_core.callbacks import BaseCallbackHandler

    class Health(BaseCallbackHandler):
        raise_error = False

        def on_llm_error(self, error, **kwargs):
            from django.core.cache import cache

            seconds = COOLDOWN_SECONDS.get(type(error).__name__)
            if seconds:
                cache.set(_down_key(model), type(error).__name__, seconds)
            elif type(error).__name__ == "RateLimitError":
                # Remembered for as long as the provider asked, so no later step of the answer waits for it.
                wait = retry_after(error)
                cache.set(_limited_key(model), True, max(1, round(min(wait if wait is not None else 5, 300))))

    return Health()


@lru_cache(maxsize=16)
def chat_model(model, key):
    import litellm
    from langchain_litellm import ChatLiteLLM  # slow to import, so only when a model is needed

    litellm.telemetry = False
    litellm.suppress_debug_info = True
    return ChatLiteLLM(
        model=model,
        api_key=key,
        request_timeout=settings.LLM_TIMEOUT,
        max_retries=1,  # the next model in the chain is a better second try
        max_tokens=MAX_REPLY_TOKENS,
        model_kwargs={"reasoning_effort": "low"} if "gpt-oss" in model else {},
        callbacks=[_health(model)],
    )


def _chain(entries, prepare):
    """The first model, with the others as fallbacks for errors and rate limits."""
    first, *rest = [prepare(chat_model(*entry)) for entry in healthy_first(entries)]
    return first.with_fallbacks(rest) if rest else first


def _patient(prepare):
    """The good models, then the best one again after a short wait, and the small one only as a last resort.

    Per-minute limits clear within seconds, and the small model mixes up which insurer said what.
    """
    from langchain_core.runnables import RunnableLambda

    good = healthy_first(_distinct(models("agent") + models("backup")))
    best = prepare(chat_model(*good[0]))

    def wait(messages):
        from django.core.cache import cache

        # Worth waiting only when the provider said the limit clears within WAIT_SECONDS.
        if cache.get(_limited_key(good[0][0])) or cache.get(_down_key(good[0][0])):
            raise RuntimeError("The best model is still limited; the next one answers instead.")
        time.sleep(WAIT_SECONDS)
        return best.invoke(messages)

    last = [prepare(chat_model(*entry)) for entry in models("router") if entry not in good]
    return best.with_fallbacks([*(prepare(chat_model(*entry)) for entry in good[1:]), RunnableLambda(wait), *last])


class _Structured:
    def __init__(self, entries):
        self.entries = entries

    def with_structured_output(self, schema):
        return _chain(self.entries, lambda model: model.with_structured_output(schema))


def router_llm():
    """Small and fast: understands the message."""
    return _Structured(_distinct(models("router") + models("backup") + models("agent")))


def judge_llm():
    """Weighs a claim against the policy wording: the larger model first."""
    return _Structured(_distinct(models("agent") + models("backup") + models("router")))


def vision_llm():
    """Reads uploaded claim documents."""
    return _Structured(models("vision"))


def agent_with_tools(tools, force=False):
    """Larger: chooses tools and writes the answer. The others take over if it fails.

    force: the model must call a tool, so it cannot only say that it did something.
    """
    choice = {"tool_choice": "required"} if force else {}
    return _patient(lambda model: model.bind_tools(tools, **choice) if tools else model)


def _distinct(entries):
    return list(dict.fromkeys(entries))


def text_of(message):
    """Plain text of a reply, whether the model returned a string or content blocks."""
    content = message.content
    if isinstance(content, str):
        return content.strip()
    return "".join(
        block if isinstance(block, str) else block.get("text", "")
        for block in content if isinstance(block, str) or block.get("type") == "text"
    ).strip()

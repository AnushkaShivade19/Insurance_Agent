"""Which model provider each API key belongs to.

Put any key in LLM_API_KEY: the first letters show whose it is. A provider's own variable works too.
Several keys (comma-separated, or in several variables) become fallbacks, in the order below.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    variable: str
    prefixes: tuple
    agent: str = ""   # LiteLLM names: provider/model
    router: str = ""
    backup: str = ""  # second choice for both jobs
    vision: str = ""


# Providers without default models need LLM_AGENT_MODEL and LLM_ROUTER_MODEL.
PROVIDERS = {
    "groq": Provider("GROQ_API_KEY", ("gsk_",), "groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b",
                     "groq/qwen/qwen3.8-27b", "groq/qwen/qwen3.8-27b"),
    "gemini": Provider("GEMINI_API_KEY", ("AIza", "AQ."), "gemini/gemini-3.8-flash", "gemini/gemini-3.5-flash-lite",
                       vision="gemini/gemini-3.5-flash-lite"),
    "openrouter": Provider("OPENROUTER_API_KEY", ("sk-or-",)),
    "anthropic": Provider("ANTHROPIC_API_KEY", ("sk-ant-",), "anthropic/claude-opus-5-5", "anthropic/claude-haiku-5-5",
                          vision="anthropic/claude-haiku-5-5"),
    "openai": Provider("OPENAI_API_KEY", ("sk-",)),  # last: its prefix also starts the two above
}


def provider_of(key):
    for name, provider in PROVIDERS.items():
        if key.startswith(provider.prefixes):
            return name
    return ""


def find_keys(env, model=""):
    """{provider: key}. The key itself decides, so a Groq key in the Gemini variable still goes to Groq.

    A key nobody recognises belongs to the variable it is in, or to the provider named in `model`.
    """
    found = {}
    named = [("LLM_API_KEY", model.split("/")[0] if "/" in model else "")]
    named += [(provider.variable, name) for name, provider in PROVIDERS.items()]
    for variable, owner in named:
        for key in (env.get(variable) or "").split(","):
            key = key.strip()
            name = provider_of(key) or owner
            if key and name:
                found.setdefault(name, key)
    order = list(PROVIDERS)
    return dict(sorted(found.items(), key=lambda item: order.index(item[0]) if item[0] in order else len(order)))

"""What happened inside one chat turn: every model call (which model, for which step, how long, how many tokens,
and whether it failed over to the next model), kept for the turn's trace (evals.TurnTrace).

    recorder = ModelCalls()
    graph.stream(state, {"callbacks": [recorder]})
    recorder.calls  ->  [{"node": "understand", "model": "groq/...", "ms": 412, "input_tokens": 900, ...}]

LangGraph passes the callbacks down to every model a node calls, the router's fallbacks included.
"""
import time

from langchain_core.callbacks import BaseCallbackHandler


def _model_of(serialized, kwargs):
    params = kwargs.get("invocation_params") or {}
    return str(params.get("model") or params.get("model_name") or (serialized or {}).get("kwargs", {}).get("model") or "unknown")


def _usage(response):
    """(input, output) tokens from whichever place the provider put them."""
    output = response.llm_output or {}
    usage = output.get("token_usage") or output.get("usage") or {}
    if hasattr(usage, "model_dump"):
        usage = usage.model_dump()
    if not usage:
        for generations in response.generations or []:
            for generation in generations:
                meta = getattr(getattr(generation, "message", None), "usage_metadata", None)
                if meta:
                    return meta.get("input_tokens", 0), meta.get("output_tokens", 0)
    return (usage.get("prompt_tokens") or usage.get("input_tokens") or 0,
            usage.get("completion_tokens") or usage.get("output_tokens") or 0)


class ModelCalls(BaseCallbackHandler):
    """Collects one record per model call. Never raises: telemetry must not break a turn."""

    raise_error = False

    def __init__(self):
        self.calls = []
        self._open = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self._open[run_id] = {"node": (metadata or {}).get("langgraph_node", ""),
                              "model": _model_of(serialized, kwargs), "started": time.monotonic()}

    def on_llm_start(self, serialized, prompts, *, run_id, metadata=None, **kwargs):
        self.on_chat_model_start(serialized, [], run_id=run_id, metadata=metadata, **kwargs)

    def _close(self, run_id, **extra):
        started = self._open.pop(run_id, None)
        if started is None:
            return
        self.calls.append({"node": started["node"], "model": started["model"],
                           "ms": round((time.monotonic() - started["started"]) * 1000), **extra})

    def on_llm_end(self, response, *, run_id, **kwargs):
        try:
            inputs, outputs = _usage(response)
        except Exception:
            inputs, outputs = 0, 0
        self._close(run_id, ok=True, input_tokens=int(inputs or 0), output_tokens=int(outputs or 0))

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._close(run_id, ok=False, error=type(error).__name__)

    # ------------------------------------------------------------ totals
    @property
    def tokens(self):
        return sum(c.get("input_tokens", 0) + c.get("output_tokens", 0) for c in self.calls)

    @property
    def models(self):
        """The models that answered, in order, without repeats."""
        seen = []
        for call in self.calls:
            if call.get("ok") and call["model"] not in seen:
                seen.append(call["model"])
        return seen

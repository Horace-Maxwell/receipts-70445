"""Model backends.

anthropic: calls the Anthropic API with RECEIPTS_ANTHROPIC_API_KEY.
relay:     writes the prompt to relay/requests/<id>.md and reads relay/responses/<id>.json.
           Used before the team had an API key: an operator (Claude Code subagents) answered each request
           in a fresh context with the same prompt. Same code path, different transport.
"""
import json
import os
import re

from .config import ANTHROPIC_EFFORT, ANTHROPIC_KEY, ANTHROPIC_MODEL, LLM_BACKEND, RELAY_DIR


class Pending(Exception):
    """The relay has not answered this request yet."""


class LLMError(RuntimeError):
    """The model call failed in a way a user should hear about (no key, refusal, rate limit, outage)."""

    def __init__(self, message, code="model_error", retryable=False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


def available():
    """True if live model calls can be made (an API key is configured)."""
    return bool(os.environ.get("RECEIPTS_ANTHROPIC_API_KEY") or ANTHROPIC_KEY)


def complete(request_id, system, user, backend=None, api_key=None):
    """api_key: a caller's own key for this one call (the web page's bring-your-own-key runs); never stored."""
    backend = backend or LLM_BACKEND
    if backend == "anthropic":
        return _anthropic(system, user, api_key)
    if backend == "relay":
        return _relay(request_id, system, user)
    raise ValueError(backend)


def _anthropic(system, user, api_key=None):
    """One call to Claude. Defaults: Claude Opus 5.5 at medium effort (adaptive thinking is always on for it).

    The server-side fallback re-runs the request on another model if Opus declines it (refusal), so a brief is not
    lost to a false-positive safety decline.
    """
    import anthropic
    key = api_key or os.environ.get("RECEIPTS_ANTHROPIC_API_KEY") or ANTHROPIC_KEY  # read at call time, not import time
    if not key:
        raise LLMError("No model key configured: set RECEIPTS_ANTHROPIC_API_KEY.", "no_api_key")
    # The SDK retries 408/409/429/5xx and connection errors itself (max_retries); one brief rarely takes 2 minutes.
    client = anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com", timeout=300.0, max_retries=2)
    try:
        msg = client.beta.messages.create(
            model=os.environ.get("RECEIPTS_MODEL") or ANTHROPIC_MODEL,
            max_tokens=16000,
            output_config={"effort": os.environ.get("RECEIPTS_EFFORT") or ANTHROPIC_EFFORT},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.AuthenticationError as e:
        raise LLMError("The model key was rejected.", "bad_api_key") from e
    except anthropic.RateLimitError as e:
        raise LLMError("The model is rate-limited right now; try again in a minute.", "rate_limited", True) from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"The model API returned {e.status_code}.", "model_api_error", e.status_code >= 500) from e
    except anthropic.APIConnectionError as e:  # includes APITimeoutError
        raise LLMError("Could not reach the model API.", "model_unreachable", True) from e
    if msg.stop_reason == "refusal":
        cat = getattr(getattr(msg, "stop_details", None), "category", None)
        raise LLMError(f"The model declined this request (category: {cat}).", "refusal")
    if msg.stop_reason == "max_tokens":
        raise LLMError("The model ran out of output tokens before finishing the brief.", "truncated", True)
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _relay(request_id, system, user):
    req = RELAY_DIR / "requests" / f"{request_id}.md"
    resp = RELAY_DIR / "responses" / f"{request_id}.json"
    if resp.exists():
        return resp.read_text()
    req.parent.mkdir(parents=True, exist_ok=True)
    req.write_text("# SYSTEM\n\n" + system + "\n\n# USER\n\n" + user + "\n")
    raise Pending(request_id)


def parse_json(text):
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))

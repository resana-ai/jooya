"""Jooya's model calls. They go through Resana Core, which holds the provider keys, budgets and audit
trail. A model only ever proposes words: scoring, limits, approving and sending never ask one."""

import json
import os
import re
from typing import Any, Dict, List, Literal, Optional

from py_common.core_client import CoreError, get_core_client

from jooya_api.ai.pii import PIIMasker

__all__ = ["AIUnavailable", "PIIMasker", "chat", "chat_json"]
_masker = PIIMasker()


class AIUnavailable(Exception):
    """Core has no answer from a model right now. Callers say so, or carry on without one."""


def _proposal_text(answer: object) -> str:
    """Only accept a complete text result, even if a truncated reply looks like valid JSON."""
    if not isinstance(answer, dict) or answer.get("error"):
        raise AIUnavailable
    choices = answer.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise AIUnavailable
    choice = choices[0]
    if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
        raise AIUnavailable
    message = choice.get("message")
    if (
        not isinstance(message, dict)
        or message.get("role") != "assistant"
        or message.get("refusal")
        or message.get("tool_calls")
        or message.get("function_call")
    ):
        raise AIUnavailable
    content = message.get("content")
    if not isinstance(content, str):
        raise AIUnavailable
    text = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL | re.IGNORECASE).strip()
    if not text or re.search(r"</?think\b", text, re.IGNORECASE):
        raise AIUnavailable
    return text


DraftTask = Literal["LETTER", "QUOTES", "RULE", "SEARCH"]


def free_draft(task: DraftTask) -> bool:
    """Use compact prompts only for tasks explicitly routed to free models."""
    return bool(os.getenv(f"JOOYA_AI_{task}_MAX_TOKENS", "").strip())


def _target(task: DraftTask | None, limit: int) -> tuple[str, int]:
    """Only opted-in interactive tasks may use extra reasoning tokens, on a free-only endpoint."""
    configured = os.getenv(f"JOOYA_AI_{task}_MAX_TOKENS", "").strip() if task else ""
    if not configured:
        return "/ai/openai/v1/chat/completions", limit
    # Never fall back to the ordinary route on an invalid setting or an older Core.
    if not re.fullmatch("[1-9][0-9]{0,3}", configured) or not limit < int(configured) <= 4096:
        raise AIUnavailable
    return "/ai/openai/free/v1/chat/completions", int(configured)


async def chat(
    route: Literal["fast", "smart"],
    system: str,
    messages: List[Dict[str, Any]],
    *,
    max_tokens: int = 1500,
    task: DraftTask | None = None,
    timeout: float = 95,  # a little longer than Core gives a model, so that Core's answer is heard
    meter: Optional[Dict[str, int]] = None,
) -> str:
    """One answer; ``meter`` counts the calls and the tokens Core reports. Phone numbers, emails, cards and national codes are masked before they leave."""
    path, max_tokens = _target(task, max_tokens)
    body: dict[str, Any] = {
        "model": route,
        "messages": _masker.mask_messages([{"role": "system", "content": system}, *messages]),
        "max_tokens": max_tokens,
    }
    if task == "LETTER" and path == "/ai/openai/free/v1/chat/completions":
        # Older Core versions use the JSON type alone. Newer installations can
        # opt into a non-executable, single-field output for this named draft.
        body["response_format"] = {"type": "json_object", "name": "jooya_letter"}
    else:
        body["temperature"] = 0.3
    try:
        answer = await get_core_client().call("POST", path, timeout=timeout, json=body)
        if meter is not None:
            meter["calls"] = meter.get("calls", 0) + 1
            used = (answer.get("usage") or {}).get("total_tokens") or 0
            meter["tokens"] = meter.get("tokens", 0) + int(used)
        return _proposal_text(answer)
    except (CoreError, AttributeError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise AIUnavailable from exc


async def chat_json(
    route: Literal["fast", "smart"], system: str, message: str, **options: Any
) -> Dict[str, Any]:
    """One answer that has to be a JSON object. Anything else counts as no answer."""
    text = await chat(route, system, [{"role": "user", "content": message}], **options)
    start, end = text.find("{"), text.rfind("}")
    try:
        found = json.loads(text[start : end + 1])
    except ValueError as exc:
        raise AIUnavailable from exc
    if not isinstance(found, dict):
        raise AIUnavailable
    return found

"""Tool conversations as text in the Qwen3 tool format (design D5, D6).

`tools` and `messages` are as the app sent them to Ollama. The tags are plain text, not special
tokens. The text is returned in parts, each saying whether it counts in the loss.
"""

from __future__ import annotations

import json
import re
from typing import Any, NamedTuple

from dndllm.tokenizer.train import EOT
from dndllm.training.pairs import IM_START
from dndllm.training.samples import IM_END

TOOLS_HEAD = (
    "# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
    "You are provided with function signatures within <tools></tools> XML tags:\n<tools>\n"
)
TOOLS_TAIL = (
    "\n</tools>\n\nFor each function call, return a json object with function name and arguments "
    "within <tool_call></tool_call> XML tags:\n<tool_call>\n"
    '{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call>'
)
_CALL = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)


class RenderError(ValueError):
    """A conversation that cannot be written in the format."""


class Part(NamedTuple):
    text: str
    counts: bool  # in the loss: an assistant turn and its end marker


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _name(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _content(message: dict) -> str:
    text = message.get("content") or ""
    if any(marker in text for marker in (IM_START, IM_END, EOT)):
        raise RenderError("a message holds a chat marker of ours")
    return text


def _call(call: dict) -> str:
    function = call["function"]
    arguments = function.get("arguments") or {}
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    body = f'{{"name": {_name(function["name"])}, "arguments": {_compact(arguments)}}}'
    return f"<tool_call>\n{body}\n</tool_call>"


def _tools(tools: list[dict]) -> str:
    lines = [f'{{"type": "function", "function": {_compact(t["function"])}}}' for t in tools]
    return TOOLS_HEAD + "\n".join(lines) + TOOLS_TAIL


def first_call(messages: list[dict]) -> tuple[int, str] | None:
    """Where the first tool call is (its message's index) and the tool it names."""
    for i, message in enumerate(messages):
        if message["role"] == "assistant" and message.get("tool_calls"):
            return i, message["tool_calls"][0]["function"]["name"]
    return None


def render(tools: list[dict], messages: list[dict]) -> list[Part]:
    """The conversation, every turn closed. Assistant turns count from the first tool call on:
    one before it is the app's own "which book?" question, which the model never writes."""
    system = [_content(m) for m in messages if m["role"] == "system"]
    if tools:
        system.append(_tools(tools))
    parts = [Part(f"{IM_START}system\n" + "\n\n".join(system) + f"{IM_END}\n", False)]
    first = first_call(messages)
    start = first[0] if first else 0
    results: list[str] = []

    def flush() -> None:
        if results:
            parts.append(Part(f"{IM_START}user\n" + "\n".join(results) + f"{IM_END}\n", False))
            results.clear()

    for i, message in enumerate(messages):
        role, text = message["role"], _content(message)
        if role == "tool":
            results.append(f"<tool_response>\n{text}\n</tool_response>")
            continue
        flush()
        if role == "user":
            parts.append(Part(f"{IM_START}user\n{text}{IM_END}\n", False))
        elif role == "assistant":
            calls = [_call(c) for c in message.get("tool_calls") or []]
            body = "\n".join(([text] if text else []) + calls)
            parts.append(Part(f"{IM_START}assistant\n", False))
            parts.append(Part(f"{body}{IM_END}", i >= start))
            parts.append(Part("\n", False))
        elif role != "system":
            raise RenderError(f"a message has the role {role!r}")
    flush()
    return parts


def parse_call(said: str) -> str | None:
    """The tool named by the first tool call in what the model said; None when there is none or
    it is not a JSON object of a name and arguments."""
    found = _CALL.search(said)
    if not found:
        return None
    try:
        call = json.loads(found[1])
    except json.JSONDecodeError:
        return None
    if not isinstance(call, dict) or not isinstance(call.get("arguments"), dict):
        return None
    name = call.get("name")
    return name if isinstance(name, str) else None

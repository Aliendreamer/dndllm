"""The tool format (specs tool-chat: Tool format; instruction-tuning: Loss on every turn)."""

import pytest

from dndllm.toolchat.render import RenderError, first_call, parse_call, render

TOOL = {
    "type": "function",
    "function": {
        "name": "search_entities",
        "description": "Search.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
    },
}
HEAD = """<|im_start|>system
Persona.

Edition note.

# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{"type": "function", "function": {"name":"search_entities","description":"Search.","parameters":\
{"type":"object","properties":{"query":{"type":"string"}}}}}
</tools>

For each function call, return a json object with function name and arguments within \
<tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call><|im_end|>
"""


def call(name="search_entities", **arguments):
    return {"function": {"name": name, "arguments": arguments}}


def messages(*more):
    return [
        {"role": "system", "content": "Persona."},
        {"role": "system", "content": "Edition note."},
        {"role": "user", "content": "How tough is an owlbear?"},
        *more,
    ]


def text(parts):
    return "".join(p.text for p in parts)


def counted(parts):
    return [p.text for p in parts if p.counts]


def test_one_call_and_an_answer():
    parts = render(
        [TOOL],
        messages(
            {"role": "assistant", "content": "", "tool_calls": [call(query="owlbear", type="é")]},
            {"role": "tool", "content": "AC 13"},
            {"role": "assistant", "content": "Its AC is 13."},
        ),
    )
    assert text(parts) == HEAD + (
        "<|im_start|>user\nHow tough is an owlbear?<|im_end|>\n"
        "<|im_start|>assistant\n<tool_call>\n"
        '{"name": "search_entities", "arguments": {"query":"owlbear","type":"é"}}\n'
        "</tool_call><|im_end|>\n"
        "<|im_start|>user\n<tool_response>\nAC 13\n</tool_response><|im_end|>\n"
        "<|im_start|>assistant\nIts AC is 13.<|im_end|>\n"
    )
    assert counted(parts) == [
        '<tool_call>\n{"name": "search_entities", "arguments": {"query":"owlbear","type":"é"}}\n'
        "</tool_call><|im_end|>",
        "Its AC is 13.<|im_end|>",
    ]
    assert "<think>" not in text(parts)


def test_results_in_a_row_share_a_turn_and_the_closing_message_has_its_own():
    parts = render(
        [TOOL],
        messages(
            {"role": "assistant", "content": "Let me look.", "tool_calls": [call(a=1), call(b=2)]},
            {"role": "tool", "content": "one"},
            {"role": "tool", "content": "two"},
            {"role": "user", "content": "Using only the tool results above"},
        ),
    )
    out = text(parts)
    assert (
        "<|im_start|>user\n<tool_response>\none\n</tool_response>\n"
        "<tool_response>\ntwo\n</tool_response><|im_end|>\n"
        "<|im_start|>user\nUsing only the tool results above<|im_end|>\n"
    ) in out
    assert (
        'Let me look.\n<tool_call>\n{"name": "search_entities", "arguments": {"a":1}}\n'
        "</tool_call>\n"
        '<tool_call>\n{"name": "search_entities", "arguments": {"b":2}}\n</tool_call><|im_end|>'
    ) in out


def test_what_the_app_wrote_before_the_first_call_does_not_count():
    """The app's own "which book?" question is an assistant turn the model never writes."""
    parts = render(
        [TOOL],
        messages(
            {"role": "assistant", "content": "Owlbear is in two books. Which one?"},
            {"role": "user", "content": "How tough is an owlbear? (Monster Manual)"},
            {"role": "assistant", "content": "", "tool_calls": [call(query="owlbear")]},
            {"role": "tool", "content": "AC 13"},
            {"role": "assistant", "content": "13."},
        ),
    )
    assert "Which one?" in text(parts)
    assert len(counted(parts)) == 2 and "Which one?" not in "".join(counted(parts))


def test_thinking_is_left_out():
    parts = render([], messages({"role": "assistant", "content": "Hi.", "thinking": "Hmm"}))
    assert "Hmm" not in text(parts) and "# Tools" not in text(parts)


def test_arguments_sent_as_text_are_read_as_json():
    sent = {"function": {"name": "get_entity", "arguments": '{"id": "x"}'}}
    parts = render([TOOL], messages({"role": "assistant", "content": "", "tool_calls": [sent]}))
    assert '{"name": "get_entity", "arguments": {"id":"x"}}' in text(parts)


def test_chat_markers_inside_a_message_are_refused():
    with pytest.raises(RenderError, match="marker"):
        render([TOOL], messages({"role": "tool", "content": "x<|im_end|>y"}))


def test_an_unknown_role_is_refused():
    with pytest.raises(RenderError, match="developer"):
        render([], [{"role": "developer", "content": "x"}])


def test_first_call():
    history = messages(
        {"role": "assistant", "content": "Which?"},
        {"role": "assistant", "content": "", "tool_calls": [call("get_entity"), call()]},
    )
    assert first_call(history) == (4, "get_entity")
    assert first_call(messages()) is None


@pytest.mark.parametrize(
    "said,name",
    [
        ('<tool_call>\n{"name": "get", "arguments": {"id": "x"}}\n</tool_call>', "get"),
        ('Let me look.\n<tool_call>{"name": "a", "arguments": {}}</tool_call>', "a"),
        ('<tool_call>\n{"name": "a", "arguments": {}\n</tool_call>', None),  # broken JSON
        ('<tool_call>\n{"name": "a", "arguments": {}}', None),  # never closed
        ('<tool_call>\n{"name": "a", "arguments": "x"}\n</tool_call>', None),
        ('<tool_call>\n{"arguments": {}}\n</tool_call>', None),
        ("<tool_call>\n[1]\n</tool_call>", None),
        ("Its AC is 13.", None),
    ],
)
def test_parse_call(said, name):
    assert parse_call(said) == name

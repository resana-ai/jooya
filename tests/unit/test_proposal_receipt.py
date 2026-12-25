"""The draft helper cannot accept a tool side effect or a partial message."""

import pytest
from jooya_api.ai import AIUnavailable, _proposal_text

TEXT = "This week I practised Python."
MESSAGE = {"role": "assistant", "content": TEXT}
GOOD = {"message": MESSAGE, "finish_reason": "stop"}


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"error": {"code": 403}, "choices": [GOOD]},
        {"choices": []},
        {"choices": [GOOD, GOOD]},
        {"choices": [{"message": MESSAGE}]},
        {"choices": [{"finish_reason": "stop", "message": None}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "content": [TEXT]}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "role": "tool"}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "tool_calls": [{}]}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "refusal": "No"}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "function_call": {"name": "write"}}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "content": "<think>private"}}]},
        {"choices": [{"finish_reason": "stop", "message": {**MESSAGE, "content": "  "}}]},
    ],
)
def test_incomplete_or_unexpected_envelope_is_unavailable(reply):
    with pytest.raises(AIUnavailable):
        _proposal_text(reply)


def test_only_the_completed_visible_message_is_used():
    message = {**MESSAGE, "content": "<think>private</think>\n" + TEXT, "tool_calls": []}
    assert _proposal_text({"choices": [{**GOOD, "message": message}]}) == TEXT

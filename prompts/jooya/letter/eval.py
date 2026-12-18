"""What the letter check lets through and what it refuses, and that the prompt here is the one sent."""

import json
from pathlib import Path

import pytest
from jooya_api.ai.letter import SYSTEM, letter_problems

HERE = Path(__file__).parent
CASES = [json.loads(line) for line in (HERE / "golden.jsonl").read_text("utf-8").splitlines()]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_letters(case):
    job = case["input"]
    found = letter_problems(
        case["letter"],
        job["facts"],
        title=job["title"],
        company=job["company"],
        requirements=job["requirements"],
    )
    assert found == case["problems"]


def test_the_prompt_is_the_one_in_use():
    assert SYSTEM in (HERE / "prompt.md").read_text("utf-8")

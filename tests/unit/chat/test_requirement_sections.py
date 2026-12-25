"""Employment conditions are not skills a person needs to learn."""

import pytest
from jooya_chat.forwarding.extractor import ForwardedPostExtractor


@pytest.mark.parametrize(
    "block,condition",
    [
        ("Requirements: Python, Django.", "Full time remote."),
        ("Skills:\n- Python\n- Django", "• Part-time hybrid"),
        ("نیازمندی‌ها:\n- Python\n- Django", "تمام‌وقت و دورکاری"),
        ("مهارت‌ها: Python، Django", "نوع همکاری: حضوری"),
        ("Qualifications:\n1. Python\n2. Django", "Work location: Tehran"),
        ("تخصص‌ها:\n• Python\n• Django", "مزایای شغلی: بیمه"),
    ],
)
def test_conditions_terminate_a_skill_list(block, condition):
    raw = f"Developer\n{block}\n{condition}\n- Free meals"
    posting = ForwardedPostExtractor.parse_job_text(raw)
    assert set(posting.requirements) == {"Python", "Django"}


@pytest.mark.parametrize(
    "heading,items",
    [
        ("Skills", ["Structured writing", "Quality control"]),
        ("مهارت‌های لازم", ["تدوین گزارش", "مدیریت زمان"]),
    ],
)
def test_keep_bullets_and_numbered_non_technical_skills(heading, items):
    raw = f"Editor\n{heading}:\n1. {items[0]}\n• {items[1]}\nBenefits:\n- Flexible hours"
    assert set(ForwardedPostExtractor.parse_job_text(raw).requirements) == set(items)

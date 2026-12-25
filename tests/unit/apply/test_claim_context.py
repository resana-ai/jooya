"""A vacancy may be named in a letter but cannot substantiate a personal claim."""

from types import SimpleNamespace

import pytest
from jooya_api.ai import answers
from jooya_api.ai.letter import letter_problems


@pytest.mark.parametrize(
    "continuation,valid",
    [
        ("سه سال توسعهٔ سامانهٔ سفارش بر عهده‌ام بوده است", True),
        ("۳ سال توسعهٔ سامانهٔ سفارش بر عهده‌ام بوده است", True),
        ("پنج سال توسعهٔ سامانهٔ سفارش بر عهده‌ام بوده است", False),
        ("سه سال با پایتون کار کرده‌ام", False),
        ("سه سال با FastAPI کار کرده‌ام", False),
        ("بیش از سه سال توسعهٔ سامانهٔ سفارش بر عهده‌ام بوده است", False),
    ],
)
def test_persian_duration_after_a_complete_work_clause(continuation, valid):
    text = f"با سلام، علاقه‌مندم دربارهٔ این موقعیت صحبت کنیم. با Python و FastAPI کار می‌کنم و {continuation}."
    facts = ["Python", "FastAPI", "سه سال توسعهٔ سامانهٔ سفارش"]
    issues = letter_problems(text, facts, title="", company="")
    assert ("years" not in issues) == valid


@pytest.mark.parametrize(
    "phrase,problem",
    [
        ("I build services using docker.", "term"),
        ("I have used Docker in production.", "term"),
        ("I have managed AWS operations.", "term"),
        ("I have 3 years of experience.", "years"),
        ("I have 3-years of experience.", "years"),
        ("سه سال با داکر کار کردم.", "term"),
        ("من ۳ سال سابقه دارم.", "years"),
    ],
)
def test_vacancy_terms_are_not_personal_evidence(phrase, problem):
    text = f"Hello, I am applying for the Docker Engineer role at AWS Labs. {phrase} I can discuss this in person."
    wrong = letter_problems(
        text, ["I delivered 3 reports."], title="Docker Engineer", company="AWS Labs"
    )
    assert problem in wrong


@pytest.mark.parametrize(
    "experience,fact",
    [
        ("I have three years of Python experience", "3 years of Python"),
        ("I worked with Python for three years", "3 years of Python"),
        ("I worked three years in Python", "3 years of Python"),
        ("I have 3.5 years of Python experience", "3.5 years of Python"),
        ("من برای سه سال با پایتون کار کردم", "3 years of Python"),
        ("I have 3 years of Python experience", "Three years of Python"),
        ("من سه سال با پایتون کار کرده‌ام", "3 years of Python"),
        ("I have three years of Python experience", "۳ سال با پایتون کار کردم"),
        ("I have one year of Python experience", "1 year of Python"),
        ("من ۱ سال با پایتون کار کردم", "یک سال پایتون"),
    ],
)
def test_a_spelled_exact_duration_can_be_written_in_the_other_language(experience, fact):
    text = (
        f"با سلام و احترام، برای همکاری با تیم شما درخواست می‌دهم. {experience}. با سپاس از وقت شما."
    )
    if experience.startswith("I "):
        text = (
            f"Dear team, {experience}. I would be happy to discuss the role at a convenient time."
        )
    assert letter_problems(text, [fact], title="Developer", company="Atlas") == []


@pytest.mark.parametrize(
    "experience,fact",
    [
        ("three years of Python", "3 months Python"),
        ("3.5 years of Python", "more than 3.5 years of Python"),
        ("over 3.5 years of Python", "3.5 years of Python"),
        ("3 years of Python", "3 years of Java. I learned Python later."),
        ("3 years of Python", "3 years of Java, I learned Python later."),
        ("3 years of Python", "۳ سال با جاوا کار کردم، پایتون را بعداً یاد گرفتم."),
        ("3 years of Python", "3 years or more of Python"),
        ("3 years or more of Python", "3 years of Python"),
        ("۳ سال یا بیشتر با پایتون", "۳ سال با پایتون"),
        ("3 years of Python", "3 years+ of Python"),
        ("used Java for three years", "3 years of Python"),
        ("با جاوا به مدت ۳ سال کار کردم", "۳ سال پایتون"),
        ("three years of Python", "3 reports in Python"),
        ("three years of Python", "2 years of Python"),
        ("three years of Python", "23 years of Python"),
        ("three years of Python", "twenty three years of Python"),
        ("twenty three years of Python", "3 years of Python"),
        ("twenty-three years of Python", "3 years of Python"),
        ("twenty three years of Python", "three years of Python"),
        ("over three years of Python", "3 years of Python"),
        ("eleven years of Python", "3 years of Python"),
        ("seventeen years of Python", "3 years of Python"),
        ("3+ years of Python", "3 years of Python"),
        ("3 plus years of Python", "3 years of Python"),
        ("3 yrs of Python", "3 months of Python"),
        ("پانزده سال پایتون", "۳ سال پایتون"),
        ("یازده سال پایتون", "۳ سال پایتون"),
        ("۳ ساله پایتون", "۳ ماه پایتون"),
        ("more than three years of Python", "3 years of Python"),
        ("3 years of Python", "over three years of Python"),
        ("سه سال با پایتون", "۳ ماه پایتون"),
        ("سه سال با پایتون", "بیست و سه سال با پایتون"),
        ("بیست و سه سال با پایتون", "3 years of Python"),
        ("سه سال با پایتون", "۲۳ سال با پایتون"),
        ("three years of Java", "3 years of Python"),
    ],
)
def test_a_duration_cannot_be_inferred_from_another_amount_or_unit(experience, fact):
    text = f"Dear team, I have {experience}. I would be happy to discuss the role at a convenient time."
    errors = letter_problems(text, [fact, "Java"], title="Developer", company="Atlas")
    assert "years" in errors


def test_years_in_the_profile_do_not_supply_a_project_count():
    body = "Dear team, I completed 3 projects with Python. I would appreciate the chance to discuss the role."
    assert "number" in letter_problems(
        body, ["3 years of Python"], title="Developer", company="Atlas"
    )


@pytest.mark.parametrize(
    "intro",
    [
        "I am applying for the Docker Engineer role at AWS Labs.",
        "I would like to apply for the position of Docker Engineer.",
        "I read your opening for Docker Engineer and would like to apply.",
        "برای موقعیت Docker Engineer در AWS Labs درخواست می‌دهم.",
        "مدیر محترم منابع انسانی AWS Labs، برای موقعیت شغلی «Docker Engineer» درخواست می‌دهم.",
    ],
)
def test_exact_target_still_fits_in_application(intro):
    body = "I have 3 years of experience delivering clean reports. I would be glad to discuss the results."
    if "مدیر" in intro or "برای" in intro:
        body = "من ۳ سال سابقه دارم. خوشحال می‌شوم درباره این فرصت بیشتر صحبت کنیم."
    assert not letter_problems(
        f"{intro} {body}", ["3 years of experience"], title="Docker Engineer", company="AWS Labs"
    )


async def test_screening_uses_only_stated_facts_and_typed_answers(monkeypatch):
    questions = ["Known?", "Docker?", "Years of Docker?", "Diploma?", "AWS?", "JSON?", "Extra?"]

    async def proposed(*args):
        return {
            "1": "Python",
            "2": "Docker",
            "3": "3 years",
            "4": "I have an MBA.",
            "5": "AWS",
            "6": {"value": "yes"},
            "7": True,
        }

    monkeypatch.setattr(answers, "chat_json", proposed)
    job = SimpleNamespace(
        id="example", title="Docker Engineer (MBA)", company_name="AWS", raw_posting={}
    )
    facts = [SimpleNamespace(content="3 Python projects", category="experience")]
    assert await answers.answers_with_model(job, facts, questions, "en") == {"Known?": "Python"}


@pytest.mark.parametrize(
    "question,answer,facts,expected",
    [
        ("How many years of Python?", "3", ["3 Python projects"], False),
        ("How many years of Python?", "3 years", ["Python", "3 years of Java"], False),
        ("چند سال سابقهٔ پایتون دارید؟", "۳ سال", ["۳ سال با جاوا کار کردم", "Python"], False),
        ("How many years of Python?", "3", ["3 years of Python"], True),
        ("How many years of Python?", "3", ["Three years of Python"], True),
        ("Years of Python?", "three years", ["3 years of Python"], True),
        ("How many years of Python?", "Three", ["3 years of Python"], True),
        ("How many years of Python?", "ten", ["3 years of Python"], False),
        ("سابقه پایتون شما چند سال است؟", "سه", ["3 years of Python"], True),
        ("Years of Python? How many projects?", "3", ["3 years of Python"], False),
        ("Years of Python?", "3", ["3 years of Java. I know Python."], False),
        ("Years of Python?", "3", ["3 years of Java, I know Python."], False),
        ("چند سال پایتون؟", "۳", ["۳ سال یا بیشتر با پایتون"], False),
        ("How many years of Python?", "3", ["twenty three years of Python"], False),
        ("How many years of Python?", "3", ["over 3 years of Python"], False),
        ("How many projects in the past 3 years?", "3", ["3 years of Python"], False),
        ("در سه سال گذشته چند پروژه داشتید؟", "۳", ["۳ سال پایتون"], False),
        ("چند سال با پایتون کار کرده‌اید؟", "۳", ["Three years of Python"], True),
        ("How many projects and how many years of Python?", "3", ["3 years of Python"], False),
        ("How many years of Python?", "3.5", ["3.5 years of Python"], True),
        ("چند سال سابقهٔ پایتون دارید؟", "۳ سال", ["3 years of Python"], True),
        ("Do you have a degree?", "Yes.", ["Python"], False),
        ("آیا مدرک کارشناسی دارید؟", "بله", ["سه سال سابقه"], False),
        ("Do you have a degree?", "I have a bachelor's degree.", ["Bachelor's degree"], True),
    ],
)
async def test_screening_requires_evidence_for_the_question(
    monkeypatch, question, answer, facts, expected
):
    async def proposed(*args):
        return {"1": answer}

    monkeypatch.setattr(answers, "chat_json", proposed)
    job = SimpleNamespace(id="example", title="Developer", company_name="Atlas", raw_posting={})
    stated = [SimpleNamespace(content=text, category="experience") for text in facts]
    result = await answers.answers_with_model(job, stated, [question], "en")
    assert result == ({question: answer} if expected else {})

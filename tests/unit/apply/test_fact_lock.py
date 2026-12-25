import uuid

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.ai.letter import letter_problems
from jooya_api.models.blocked_employer import UNKNOWN_EMPLOYER
from jooya_apply.fact_lock.compiler import FactLockCompiler, FactLockViolationError
from jooya_apply.models.fact import UserFact
from jooya_chat.dialog.gap_prompt import MissingQualificationPrompter


def test_fact_lock_compile_package_success():
    compiler = FactLockCompiler()
    seeker_id = uuid.uuid4()
    opp_id = uuid.uuid4()

    opp = Opportunity(
        id=opp_id,
        seeker_id=seeker_id,
        source="jaryan",
        job_posting_id="post_999",
        cluster_key="clk_999",
        company_name="دیجی‌کالا",
        company_domain="digikala.com",
        title="Senior Python Backend Engineer",
        city="تهران",
        match_score=92,
        strengths=["Python", "PostgreSQL"],
        gaps=["Kafka"],
        raw_posting={
            "title": "Senior Python Backend Engineer",
            "requirements": ["Python", "FastAPI", "Docker", "PostgreSQL"],
        },
    )

    fact1 = UserFact(
        id=uuid.uuid4(),
        user_id="usr_test_123",
        category="skill",
        content="تخصص در زبان پایتون (Python) و FastAPI",
        source="user_explicit",
    )
    fact2 = UserFact(
        id=uuid.uuid4(),
        user_id="usr_test_123",
        category="skill",
        content="تجربه عمیق با دیتابیس‌های رابطه‌ای به ویژه PostgreSQL و Docker",
        source="user_explicit",
    )
    fact3 = UserFact(
        id=uuid.uuid4(),
        user_id="usr_test_123",
        category="experience",
        content="۵ سال سابقه توسعه میکروسرویس‌های پرترافیک",
        source="resume_parser",
    )

    facts = [fact1, fact2, fact3]

    package = compiler.compile_package(
        seeker_id=seeker_id,
        opportunity=opp,
        facts=facts,
        resume_asset_id="file_resume_1.pdf",
    )

    assert package.seeker_id == seeker_id
    assert package.opportunity_id == opp_id
    assert package.status == "prepared"
    assert len(package.fact_lock_provenance) > 0

    # Ensure all provenance IDs are accounted for in candidate facts
    valid_ids = {str(f.id) for f in facts}
    for pid in package.fact_lock_provenance:
        assert pid in valid_ids

    # Cover letter must contain Grounded statements
    assert "دیجی‌کالا" in package.cover_letter
    assert "Senior Python Backend Engineer" in package.cover_letter
    assert package.resume_asset_id.endswith(".pdf")

    # Without a résumé no id is made up; Core attaches the person's default one
    bare = compiler.compile_package(seeker_id=seeker_id, opportunity=opp, facts=facts)
    assert bare.resume_asset_id is None


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("tone", ["formal", "plain", "warm"])
def test_the_style_changes_the_words_and_not_the_claims(language, tone):
    opp = Opportunity(
        id=uuid.uuid4(), company_name="نمونه", title="Backend Developer", raw_posting={"requirements": []}
    )
    facts = [
        UserFact(id=uuid.uuid4(), user_id="u", category=kind, content=text, source="user_explicit")
        for kind, text in (("skill", "Python"), ("skill", "SQL"), ("skill", "Docker"), ("experience", "Example Co"))
    ]
    style = {"language": language, "tone": tone, "length": "short", "closing": "My own line."}
    package = FactLockCompiler().compile_package(seeker_id=uuid.uuid4(), opportunity=opp, facts=facts, style=style)
    letter = package.cover_letter
    assert "Python" in letter and "SQL" in letter and "Docker" not in letter  # short: two skills
    assert "Backend Developer" in letter and "نمونه" in letter and letter.count("My own line.") == 1
    contents = [f.content for f in facts] + ["My own line."]
    assert letter_problems(letter, contents, title=opp.title, company="نمونه") == []


@pytest.mark.parametrize("tone", ["formal", "plain", "warm"])
@pytest.mark.parametrize("company", ["Northline Maps", UNKNOWN_EMPLOYER])
def test_english_employer_belongs_in_the_opening_sentence(tone, company):
    job = Opportunity(
        id=uuid.uuid4(), company_name=company, title="Python Developer", raw_posting={}
    )
    skill = UserFact(
        id=uuid.uuid4(), user_id="u", category="skill", content="Python", source="user_explicit"
    )
    package = FactLockCompiler().compile_package(
        uuid.uuid4(), job, [skill], style={"language": "en", "tone": tone}
    )
    greeting, paragraph, _ = package.cover_letter.split("\n\n", 2)
    assert greeting == ("Dear hiring manager," if tone == "formal" else "Hello,")
    assert "Python Developer" in paragraph
    if company == UNKNOWN_EMPLOYER:
        assert " at " not in paragraph
        assert company not in package.cover_letter
    else:
        assert " at Northline Maps" in paragraph
        assert package.cover_letter.count(company) == 1
    assert package.fact_lock_provenance == [str(skill.id)]


def test_fact_lock_raises_on_empty_facts():
    compiler = FactLockCompiler()
    seeker_id = uuid.uuid4()
    opp = Opportunity(
        id=uuid.uuid4(),
        seeker_id=seeker_id,
        source="jaryan",
        job_posting_id="post_998",
        cluster_key="clk_998",
        company_name="اسنپ‌تریپ",
        title="Backend Developer",
        match_score=80,
        raw_posting={"requirements": ["Python"]},
    )

    with pytest.raises(FactLockViolationError, match="without verified UserFacts"):
        compiler.compile_package(seeker_id=seeker_id, opportunity=opp, facts=[])


def test_validate_provenance_catches_unverified_claims():
    compiler = FactLockCompiler()
    verified_fact = UserFact(
        id=uuid.uuid4(),
        user_id="usr_test_123",
        category="skill",
        content="Python",
        source="user_explicit",
    )

    available_facts = [verified_fact]

    # Valid provenance
    assert compiler.validate_provenance("Valid text", [str(verified_fact.id)], available_facts) is True

    # Empty provenance raises violation
    with pytest.raises(FactLockViolationError, match="zero verified provenance claims"):
        compiler.validate_provenance("Unattributed text", [], available_facts)

    # Fabricated / Untracked UUID raises violation
    fake_id = str(uuid.uuid4())
    with pytest.raises(FactLockViolationError, match="does not exist in candidate verified facts"):
        compiler.validate_provenance("Fabricated text", [fake_id], available_facts)


def test_missing_qualification_prompter():
    prompter = MissingQualificationPrompter()
    opp = Opportunity(
        id=uuid.uuid4(),
        seeker_id=uuid.uuid4(),
        source="bale",
        job_posting_id="bale_opp_1",
        cluster_key="clk_bale_1",
        company_name="دیوار",
        title="Tech Lead Python",
        match_score=85,
        raw_posting={
            "requirements": ["Python", "FastAPI", "Kubernetes", "Kafka"],
        },
    )

    facts = [
        UserFact(
            id=uuid.uuid4(),
            user_id="usr_test_123",
            category="skill",
            content="Python and FastAPI",
            source="user_explicit",
        ),
    ]

    missing = prompter.find_missing_qualifications(opp, facts)
    assert "Kubernetes" in missing
    assert "Kafka" in missing
    assert "Python" not in missing

    # Generate interactive question
    q_fa = prompter.generate_gap_question(opp, "Kubernetes", locale="fa")
    assert "دیوار" in q_fa
    assert "Kubernetes" in q_fa
    assert "تا حالا در کار یا پروژه‌ای" in q_fa

    q_en = prompter.generate_gap_question(opp, "Kubernetes", locale="en")
    assert "Kubernetes" in q_en
    assert "Jooya can ground it" in q_en

    # Create new fact from answer
    new_fact = prompter.create_fact_from_response(
        user_id="usr_test_123",
        category="skill",
        content="مدیریت کلاسترهای Kubernetes در محیط عملیاتی",
    )
    assert new_fact.user_id == "usr_test_123"
    assert new_fact.source == "user_explicit"
    assert "Kubernetes" in new_fact.content

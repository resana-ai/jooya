import uuid
from datetime import datetime, timedelta, timezone

from jooya_agent.hunt.dedup import compute_cluster_key, deduplicate_postings
from jooya_agent.hunt.filters import apply_hard_filters
from jooya_agent.matching.explainer import compute_match_rationale
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.criteria import HuntCriteria


def test_cluster_key_determinism():
    k1 = compute_cluster_key("شرکت مهندسی اسنپ", "Senior Python Developer", "تهران")
    k2 = compute_cluster_key("اسنپ", "senior  python   developer", "تهران")
    assert k1 == k2
    assert k1.startswith("clk_")


def test_deduplicate_postings():
    postings = [
        {
            "id": "p1",
            "company_name": "دیجی‌کالا",
            "title": "Backend Developer",
            "city": "تهران",
            "description": "Short description",
        },
        {
            "id": "p2",
            "company_name": "شرکت دیجی کالا",
            "title": "backend developer",
            "city": "تهران",
            "description": "Longer and much more complete description of the job",
        },
    ]

    deduped = deduplicate_postings(postings)
    assert len(deduped) == 1
    # Should keep p2 because of longer description
    assert deduped[0]["id"] == "p2"


def test_hard_filters_blocklist_and_salary():
    seeker_id = uuid.uuid4()
    criteria = HuntCriteria(
        seeker_id=seeker_id,
        target_roles=["Python Developer"],
        min_salary=500000000,  # 50m Tomans
        remote_preference="remote_only",
        cities=["تهران"],
    )

    blocked = [
        BlockedEmployer(
            seeker_id=seeker_id,
            employer_name="شرکت اسنپ",
            normalized_name="اسنپ",
            domains=["snapp.cab"],
        )
    ]

    raw_postings = [
        # Blocked company
        {
            "id": "job_1",
            "company_name": "اسنپ",
            "company_domain": "snapp.cab",
            "salary_amount": 700000000,
            "remote_type": "remote",
        },
        # Below salary floor
        {
            "id": "job_2",
            "company_name": "استارتاپ ناشناس",
            "salary_amount": 300000000,
            "remote_type": "remote",
        },
        # On-site when seeker is remote_only
        {
            "id": "job_3",
            "company_name": "شرکت حضوری",
            "salary_amount": 600000000,
            "remote_type": "on_site",
            "city": "تهران",
        },
        # Valid opportunity
        {
            "id": "job_4",
            "company_name": "دیوار",
            "company_domain": "divar.ir",
            "salary_amount": 600000000,
            "remote_type": "remote",
            "city": "تهران",
        },
    ]

    passed, stopped = apply_hard_filters(raw_postings, criteria, blocked)
    assert stopped["blocked"] == 1
    assert stopped.total() == 3
    assert len(passed) == 1
    assert passed[0]["id"] == "job_4"


def test_way_of_working_contract_level_and_age():
    now = datetime.now(timezone.utc)

    def posting(number, **said):
        return {"id": number, "company_name": f"c{number}", "remote_type": "any", **said}

    def left(postings, **wanted):
        passed, stopped = apply_hard_filters(
            postings, HuntCriteria(target_roles=["x"], cities=[], **wanted), []
        )
        return [p["id"] for p in passed], dict(stopped)

    modes = [posting(1, remote_type="remote"), posting(2, remote_type="hybrid"), posting(3, remote_type="on_site")]
    assert left(modes, remote_preference="remote_only") == ([1], {"remote": 2})
    assert left(modes, remote_preference="hybrid") == ([1, 2], {"remote": 1})
    assert left(modes, remote_preference="on_site") == ([2, 3], {"remote": 1})
    # what a posting does not say, or says in unknown words, never counts against it
    kinds = [posting(1, employment_type="full_time"), posting(2, employment_type="internship"), posting(3)]
    assert left(kinds, contract_types=["full_time"]) == ([1, 3], {"contract": 1})
    levels = [posting(1, seniority="senior"), posting(2, seniority="junior"), posting(3, seniority="arshad")]
    assert left(levels, levels=["senior", "lead"]) == ([1, 3], {"level": 1})
    ages = [posting(n, posted_at=(now - timedelta(days=days)).isoformat()) for n, days in ((1, 2), (2, 20))]
    assert left([*ages, posting(3)], max_age_days=14) == ([1, 3], {"age": 1})
    # a city is found whichever keyboard was used
    city = [posting(1, remote_type="on_site", city="كرج"), posting(2, remote_type="on_site", city="قم")]
    criteria = HuntCriteria(target_roles=["x"], cities=["کرج"], remote_preference="any")
    assert [p["id"] for p in apply_hard_filters(city, criteria, [])[0]] == [1]


def test_grounded_match_rationale():
    posting = {
        "title": "Senior Python Developer",
        "description": "High throughput microservices using FastAPI and Redis",
        "requirements": ["Python", "FastAPI", "Redis", "Kafka", "Kubernetes"],
    }
    candidate_skills = ["Python", "FastAPI", "PostgreSQL"]
    target_roles = ["Senior Python Developer"]

    score, strengths, gaps = compute_match_rationale(candidate_skills, target_roles, posting)

    assert score >= 70
    assert len(strengths) == 2  # Strictly 2 strengths
    assert len(gaps) == 1       # Strictly 1 gap
    assert "Python" in strengths[0] or "FastAPI" in strengths[0]
    assert "می‌خواهد" in gaps[0] and any(skill in gaps[0] for skill in ("Redis", "Kafka", "Kubernetes"))

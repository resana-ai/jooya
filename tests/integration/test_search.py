"""Search and filters over the whole stock of openings and applications: 130 records, so more than one page."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from support import add_opportunity, add_seeker, bearer, job

ME, OTHER = "usr_me", "usr_other"
FULL = {"title": "كارشناس برنامه‌نويسي آگهي ۱۲۳", "company_name": "شرکت آبي", "city": "تهران", "match_score": 1}


@pytest.fixture
async def stock(db):
    """The rare opening has the lowest fit, so it stands on the last page. Another person has one like it."""
    seeker, other = await add_seeker(db, ME), await add_seeker(db, OTHER)
    for n in range(129):
        mode = "remote" if n % 2 else "on_site"
        await add_opportunity(db, seeker, f"co{n}", remote_type=mode, salary_floor=n * 10_000_000 or None)
    rare = await add_opportunity(db, seeker, "rare", **FULL)
    await add_opportunity(db, other, "theirs", **FULL)
    return seeker, rare


async def found(api, path="/v1/opportunities", **asked):
    answer = await api.get(path, params=asked, headers=bearer(ME))
    assert answer.status_code == 200, answer.text
    return int(answer.headers["X-Total-Count"]), answer.json()


SPELLINGS = [
    "برنامه‌نویسی",
    "برنامه نویسی",
    "برنامهنویسی",
    "نویس",
    "اگهی 123",
    "آگهی ۱۲۳",
    "كارشناس",
    "آبی تهران",
]


@pytest.mark.parametrize("words", SPELLINGS)
async def test_a_record_of_the_last_page_is_found_in_every_spelling(api, stock, words):
    total, rows = await found(api, q=words)
    assert (total, [row["id"] for row in rows]) == (1, [str(stock[1])])  # and never the other person's


async def test_filters_work_together_and_the_count_is_of_all_pages(api, stock):
    assert (await found(api))[0] == 130
    total, rows = await found(api, mode="remote", pay_from=1_000_000_000, sort="pay", limit=5)
    pays = [row["salary_floor"] for row in rows]
    assert total == 14 and pays == sorted(pays, reverse=True) and pays[0] == 1_270_000_000
    seen = [row["id"] for page in (0, 50, 100) for row in (await found(api, limit=50, offset=page))[1]]
    assert len(set(seen)) == 130
    assert (await found(api, q="PYTHON co12", min_score=90))[0] == 10  # co12 and co120 to co128


async def test_signs_find_nothing_and_break_nothing(api, stock):
    for signs in ("%", "_", "'; --", "(*)", "\\"):
        assert await found(api, q=signs) == (0, [])


async def test_applications_are_searched_beyond_the_first_page(api, db, stock):
    seeker, rare = stock
    async with db() as session:
        for n in range(130):
            opp = rare if n == 0 else await add_opportunity(db, seeker, f"sent{n}")
            package = ApplicationPackage(opportunity_id=opp, seeker_id=seeker, cover_letter="x")
            session.add(package)
            await session.flush()
            status = "veto_window" if n == 0 else "draft" if n == 1 else "submitted"
            session.add(
                ApplicationSubmission(package_id=package.id, seeker_id=seeker, channel="assisted", status=status)
            )
        await session.commit()
    path = "/v1/submissions"
    for words in SPELLINGS:
        assert (await found(api, path, q=words))[0] == 1
    assert (await found(api, path, group="yours"))[0] == 1
    total, rows = await found(api, path, group="rest", limit=100, offset=100)
    assert (total, len(rows)) == (128, 28)  # the draft is a letter to approve, no application yet
    assert (await found(api, path, group="rest", q=SPELLINGS[0])) == (0, [])


async def test_action_queue_prioritises_live_deadlines_and_separates_expired_windows(api, db):
    seeker = await add_seeker(db, ME)
    stamp = datetime.now(timezone.utc)
    async with db() as session:
        for n in range(105):
            opp = await add_opportunity(db, seeker, f"queue{n}")
            package = ApplicationPackage(opportunity_id=opp, seeker_id=seeker, cover_letter="x")
            session.add(package)
            await session.flush()
            item = ApplicationSubmission(
                package_id=package.id,
                seeker_id=seeker,
                channel="assisted",
                status="veto_window" if n < 3 else "awaiting_user",
                created_at=stamp - timedelta(hours=106 - n),
                veto_until=stamp + timedelta(hours=(3, -1, 1)[n]) if n < 3 else None,
            )
            session.add(item)
        await session.commit()
    path = "/v1/submissions"
    total, rows = await found(api, path, group="yours", limit=5)
    assert total == 104
    assert [r["company_name"] for r in rows[:2]] == ["queue2", "queue0"]
    closed, later = await found(api, path, group="rest", status="elapsed")
    assert closed == 1 and later[0]["company_name"] == "queue1"
    assert (await found(api, path, group="rest"))[0] == 1
    assert (await found(api, path, group="yours", status="elapsed"))[0] == 0


async def test_one_decision_for_several_openings(api, db, stock):
    seeker, rare = stock
    path, me = "/v1/opportunities/several", bearer(ME)
    theirs = (await api.get("/v1/opportunities", headers=bearer(OTHER))).json()[0]["id"]
    mine = [row["id"] for row in (await found(api, limit=3))[1]]
    busy = await add_opportunity(db, seeker, "busy", status="submitted")
    body = {"ids": [*mine, str(busy), theirs], "decision": "dismiss", "reason": "low_salary"}
    done = (await api.post(path, json=body, headers=me)).json()
    assert (sorted(done["changed"]), done["left"]) == (sorted(mine), 2)
    assert (await found(api, status="dismissed"))[0] == 3
    assert (await api.get("/v1/opportunities", headers=bearer(OTHER))).json()[0]["status"] == "discovered"
    back = {"ids": done["changed"], "decision": "back"}
    assert (await api.post(path, json=back, headers=me)).json()["left"] == 0
    assert (await found(api, status="dismissed"))[0] == 0


async def test_the_letter_follows_the_style_the_person_set(api, db, stock):
    seeker, rare = stock
    path, me = "/v1/seekers/me/letters", bearer(ME)
    for wrong in ("Call me: 09121234567", "me@example.com", "https://example.com"):
        assert (await api.put(path, json={"closing": wrong}, headers=me)).status_code == 422
    style = {"language": "en", "tone": "plain", "length": "short", "closing": "I can start in May."}
    assert (await api.put(path, json=style, headers=me)).json() == style
    assert (await api.get("/v1/seekers/me", headers=me)).json()["letter_style"] == style
    fact = {"category": "skill", "content": "Python"}
    assert (await api.post("/v1/seekers/me/facts", json=fact, headers=me)).status_code == 201
    made = (await api.post(f"/v1/opportunities/{rare}/prepare", headers=me)).json()
    async with db() as session:
        package = await session.get(ApplicationPackage, uuid.UUID(made["package_id"]))
    assert package.cover_letter.startswith(
        f"Hello,\n\nI am applying for the {FULL['title']} role at {FULL['company_name']}."
    )
    assert "I can start in May." in package.cover_letter


async def test_reopening_an_older_letter_preserves_the_exact_text_and_pending_review(api, db):
    me = bearer(ME)
    seeker = await add_seeker(db, ME)
    opening = await add_opportunity(db, seeker, "Northline Maps")
    fact = {"category": "skill", "content": "Python"}
    assert (await api.post("/v1/seekers/me/facts", json=fact, headers=me)).status_code == 201
    route = f"/v1/opportunities/{opening}/prepare"
    first = (await api.post(route, headers=me)).json()
    original = "Hello at Northline Maps,\n\nMy skills in this area: Python.\n\nRegards"
    async with db() as session:
        package = await session.get(ApplicationPackage, uuid.UUID(first["package_id"]))
        package.cover_letter = original
        await session.commit()
    card = "/v1/approvals/pending?card_id=" + first["approval_card_id"]
    [before] = (await api.get(card, headers=me)).json()
    assert before["package"]["cover_letter"] == original
    style = {"language": "en", "tone": "warm", "length": "short"}
    assert (await api.put("/v1/seekers/me/letters", json=style, headers=me)).status_code == 200
    reopened = (await api.post(route, headers=me)).json()
    assert reopened["package_id"] == first["package_id"]
    assert reopened["approval_card_id"] == first["approval_card_id"]
    [after] = (await api.get("/v1/approvals/pending", headers=me)).json()
    assert after["decision"] == "pending"
    assert after["package"]["cover_letter"] == original
    assert after["confirm"] == before["confirm"]


async def test_a_search_reads_every_page_of_cores_openings(api, db, core):
    await add_seeker(db, ME)
    core.jobs = [job(str(n), "Accountant", f"c{n}", []) for n in range(129)]
    core.jobs.append(job("last", "Python Developer", "last", ["Python"]))
    assert (await api.post("/v1/opportunities/hunt", headers=bearer(ME))).status_code == 200
    assert "Python Developer" in {row["title"] for row in (await found(api))[1]}

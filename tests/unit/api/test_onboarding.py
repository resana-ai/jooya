import pytest
from httpx import ASGITransport, AsyncClient
from jooya_api.main import app
from jooya_chat.cards.onboarding_summary import generate_onboarding_summary_card
from jooya_chat.intake.dialog import IntakeDialogEngine
from py_common.db.session import Base, get_db_session
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support import bearer


# In-memory async SQLite engine for unit tests
@pytest.fixture
async def test_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session

    await engine.dispose()


@pytest.fixture
def test_app(test_session):
    async def override_db():
        yield test_session

    app.dependency_overrides[get_db_session] = override_db
    yield app
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_onboard_seeker_flow(test_app):
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=bearer("usr_test_seeker_100")) as client:
        # 1. Initially seeker not found (404)
        me_resp = await client.get("/v1/seekers/me")
        assert me_resp.status_code == 404
        assert me_resp.headers["content-type"] == "application/problem+json"

        # 2. Complete onboarding
        onboard_payload = {
            "target_roles": ["Senior Python Developer", "AI Engineer"],
            "skills": ["Python", "FastAPI", "Docker", "PostgreSQL"],
            "min_salary": 500000000,  # 50m Tomans in Rials
            "salary_currency": "IRR",
            "cities": ["تهران"],
            "remote_preference": "hybrid",
            "autonomy_level": "act_with_approval",
            "daily_cap": 3,
            "primary_channel": "bale",
            "blocked_employers": [
                {
                    "employer_name": "شرکت مهندسی فناوری اسنپ",
                    "domains": ["snapp.cab"],
                    "is_current_employer": True,
                }
            ],
        }

        resp = await client.post("/v1/seekers/onboard", json=onboard_payload)
        assert resp.status_code == 201
        data = resp.json()

        assert data["user_id"] == "usr_test_seeker_100"
        assert data["status"] == "active"
        assert data["autonomy_level"] == "act_with_approval"
        assert data["criteria"]["target_roles"] == ["Senior Python Developer", "AI Engineer"]
        assert len(data["blocked_employers"]) == 1
        assert data["blocked_employers"][0]["normalized_name"] == "اسنپ"
        assert data["blocked_employers"][0]["is_current_employer"] is True

        # 3. GET /me should now return 200
        get_resp = await client.get("/v1/seekers/me")
        assert get_resp.status_code == 200
        get_data = get_resp.json()
        assert get_data["status"] == "active"
        assert len(get_data["blocked_employers"]) == 1

        # 4. Update criteria
        crit_update = {
            "target_roles": ["Lead Python Architect"],
            "min_salary": 700000000,
            "salary_currency": "IRR",
            "cities": ["تهران", "اصفهان"],
            "remote_preference": "remote_only",
            "min_match_score": 80,
        }
        update_resp = await client.put("/v1/seekers/me/criteria", json=crit_update)
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["target_roles"] == ["Lead Python Architect"]
        assert updated["remote_preference"] == "remote_only"
        assert updated["version"] == 2

        # 5. Add second blocked employer
        add_block = {
            "employer_name": "هلدینگ دیجی‌کالا",
            "domains": ["digikala.com"],
            "is_current_employer": False,
        }
        block_resp = await client.post("/v1/seekers/me/blocked-employers", json=add_block)
        assert block_resp.status_code == 201
        blocked_item = block_resp.json()
        assert blocked_item["normalized_name"] == "دیجی کالا"
        emp_id = blocked_item["id"]

        # 6. List blocked employers
        list_resp = await client.get("/v1/seekers/me/blocked-employers")
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 2

        # 7. Delete blocked employer
        del_resp = await client.delete(f"/v1/seekers/me/blocked-employers/{emp_id}")
        assert del_resp.status_code == 204

        # Verify deletion
        list_after = await client.get("/v1/seekers/me/blocked-employers")
        assert len(list_after.json()) == 1


def test_dialog_engine_turns():
    engine = IntakeDialogEngine()

    # Step 1: Start
    s1, state, prompt1, comp = engine.process_turn(0, "سلام", {}, locale="fa")
    assert s1 == 1
    assert "عنوان شغلی" in prompt1
    assert comp is False

    # Step 1 -> 2: Answer target role
    s2, state, prompt2, comp = engine.process_turn(1, "مهندس ارشد هوش مصنوعی", state, locale="fa")
    assert s2 == 2
    assert state["target_roles"] == ["مهندس ارشد هوش مصنوعی"]
    assert "مهارت‌ها" in prompt2

    # Step 2 -> 3: Answer skills
    s3, state, prompt3, comp = engine.process_turn(2, "Python, PyTorch, Docker", state, locale="fa")
    assert s3 == 3
    assert "Python" in state["skills"]

    # Test summary card generation on completed state
    summary = generate_onboarding_summary_card(
        {
            "target_roles": ["توسعه‌دهنده پایتون"],
            "skills": ["FastAPI", "SQLAlchemy"],
            "cities": ["تهران"],
            "remote_preference": "hybrid",
            "min_salary": 450000000,
            "blocked_employers": ["اسنپ"],
            "autonomy_level": "act_with_approval",
        },
        locale="fa",
    )
    assert summary["card_type"] == "onboarding_summary"
    assert summary["title"] == "آنچه گفتید"
    assert len(summary["actions"]) == 3

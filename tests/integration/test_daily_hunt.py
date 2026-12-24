import pytest
from httpx import ASGITransport, AsyncClient
from jooya_api.main import app
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.seeker import Seeker
from py_common.db.session import Base, get_db_session
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support import bearer, job


@pytest.fixture
async def hunt_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        # Seed seeker
        seeker = Seeker(
            user_id="usr_hunt_tester_200",
            status="active",
            autonomy_level="act_with_approval",
            daily_cap=3,
            intake_state={"skills": ["Python", "FastAPI", "Docker", "PostgreSQL"]},
        )
        session.add(seeker)
        await session.flush()

        # Seed criteria
        criteria = HuntCriteria(
            seeker_id=seeker.id,
            target_roles=["Senior Python Backend Engineer"],
            min_salary=450000000,
            remote_preference="any",
            cities=["تهران"],
            min_match_score=70,
        )
        session.add(criteria)

        # Seed blocked employer: Snapp
        blocked = BlockedEmployer(
            seeker_id=seeker.id,
            employer_name="گروه اسنپ",
            normalized_name="اسنپ",
            domains=["snapp.cab"],
            is_current_employer=True,
        )
        session.add(blocked)
        await session.commit()

        yield session

    await engine.dispose()


@pytest.fixture
def hunt_app(hunt_session):
    async def override_db():
        yield hunt_session

    app.dependency_overrides[get_db_session] = override_db
    yield app
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_full_hunt_and_triage_cycle(hunt_app, core):
    skills = ["Python", "FastAPI", "Kafka"]
    core.jobs = [
        job("mjob_1", "Senior Python Backend Engineer", "دیوار", skills),
        job("mjob_2", "Senior Python Backend Engineer", "شرکت اسنپ", skills),
        job("mjob_3", "Python Backend Engineer", "تپسی", skills),
        job("mjob_4", "Senior Accountant", "حسابداران", ["Excel"]),
        job("mjob_5", "Senior Python Backend Engineer", "علی‌بابا", skills, salary_max=100_000_000,
            salary_min=90_000_000),
    ]
    transport = ASGITransport(app=hunt_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=bearer("usr_hunt_tester_200")) as client:
        # 1. Trigger job hunt
        hunt_resp = await client.post("/v1/opportunities/hunt")
        assert hunt_resp.status_code == 200
        hunt_data = hunt_resp.json()

        assert hunt_data["postings_evaluated"] >= 5
        assert hunt_data["blocked_filtered"] >= 1  # Snapp must be filtered
        assert hunt_data["opportunities_found"] >= 1

        opps = hunt_data["opportunities"]
        # Verify 100% confidentiality: NO Snapp posting must exist
        for opp in opps:
            assert "اسنپ" not in opp["company_name"]
            assert opp["company_domain"] != "snapp.cab"
            assert opp["match_score"] >= 70
            assert len(opp["strengths"]) == 2
            assert len(opp["gaps"]) == 1

        target_opp_id = opps[0]["id"]

        # 2. Triage: Bookmark / Save
        save_resp = await client.post(f"/v1/opportunities/{target_opp_id}/save")
        assert save_resp.status_code == 200
        assert save_resp.json()["status"] == "saved"

        # 3. Triage: Prepare
        prep_resp = await client.post(f"/v1/opportunities/{target_opp_id}/prepare")
        assert prep_resp.status_code == 200
        assert prep_resp.json()["status"] == "preparing"

        # 4. Triage: Dismiss
        dismiss_resp = await client.post(
            f"/v1/opportunities/{target_opp_id}/dismiss",
            json={"reason": "salary_low"},
        )
        assert dismiss_resp.status_code == 200
        dismissed = dismiss_resp.json()
        assert dismissed["status"] == "dismissed"
        assert dismissed["dismiss_reason"] == "salary_low"

        # 5. Filter list by status
        list_resp = await client.get("/v1/opportunities?status=dismissed")
        assert list_resp.status_code == 200
        assert any(o["id"] == target_opp_id for o in list_resp.json())

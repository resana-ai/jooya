import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from jooya_agent.models.opportunity import Opportunity
from jooya_api.main import app as api_app
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.seeker import Seeker
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from jooya_chat.main import app as chat_app
from py_common.db.session import Base, get_db_session
from py_common.events.outbox import OutboxEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support import bearer


@pytest.fixture
async def emergency_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        # 1. Active Seeker
        seeker = Seeker(
            user_id="usr_emergency_tester_400",
            status="active",
            autonomy_level="act_with_approval",
            daily_cap=5,
            intake_state={"skills": ["Python"]},
        )
        session.add(seeker)
        await session.flush()

        # 2. Opportunity in 'preparing' state
        opp = Opportunity(
            seeker_id=seeker.id,
            source="jaryan",
            job_posting_id="post_snapp_99",
            cluster_key="clk_snapp_99",
            company_name="دیوار",
            title="Senior Developer",
            match_score=90,
            status="preparing",
            raw_posting={"requirements": ["Python"]},
        )
        session.add(opp)
        await session.flush()

        # 3. ApplicationPackage
        pkg = ApplicationPackage(
            id=uuid.uuid4(),
            opportunity_id=opp.id,
            seeker_id=seeker.id,
            resume_asset_id="resume.pdf",
            cover_letter="Cover letter text",
            screening_answers={},
            fact_lock_provenance=[str(uuid.uuid4())],
            status="prepared",
        )
        session.add(pkg)
        await session.flush()

        # 4. Draft ApplicationSubmission
        sub = ApplicationSubmission(
            package_id=pkg.id,
            seeker_id=seeker.id,
            channel="resana_apply",
            recipient="careers@divar.ir",
            status="draft",
        )
        session.add(sub)

        # 5. Pending ApprovalCard
        card = ApprovalCard(
            package_id=pkg.id,
            seeker_id=seeker.id,
            decision="pending",
        )
        session.add(card)

        await session.commit()
        yield session

    await engine.dispose()


@pytest.fixture
def test_api_app(emergency_session):
    async def override_db():
        yield emergency_session

    api_app.dependency_overrides[get_db_session] = override_db
    yield api_app
    api_app.dependency_overrides.clear()


@pytest.fixture
def test_chat_app(emergency_session):
    async def override_db():
        yield emergency_session

    chat_app.dependency_overrides[get_db_session] = override_db
    yield chat_app
    chat_app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_emergency_stop_and_queue_purge_cycle(test_api_app, emergency_session):
    transport = ASGITransport(app=test_api_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=bearer("usr_emergency_tester_400")) as client:
        # Verify status is initially active with pending items
        status_init = await client.get("/v1/emergency/status")
        assert status_init.status_code == 200
        init_data = status_init.json()
        assert init_data["status"] == "active"
        assert init_data["pending_submissions"] == 1
        assert init_data["pending_cards"] == 1

        # -----------------------------------------------------------------
        # 1. TRIGGER EMERGENCY STOP
        # -----------------------------------------------------------------
        stop_resp = await client.post(
            "/v1/emergency/stop",
            json={"reason": "urgent_user_abort", "channel": "web"},
        )
        assert stop_resp.status_code == 200
        stop_data = stop_resp.json()

        assert stop_data["status"] == "paused"
        assert stop_data["cancelled_submissions"] == 1
        assert stop_data["cancelled_cards"] == 1

        # Verify DB updates
        seeker_res = await emergency_session.execute(
            select(Seeker).where(Seeker.user_id == "usr_emergency_tester_400")
        )
        seeker = seeker_res.scalars().first()
        assert seeker.status == "paused"

        # Verify submission cancelled
        sub_res = await emergency_session.execute(
            select(ApplicationSubmission).where(ApplicationSubmission.seeker_id == seeker.id)
        )
        sub = sub_res.scalars().first()
        assert sub.status == "cancelled"

        # Verify card rejected
        card_res = await emergency_session.execute(
            select(ApprovalCard).where(ApprovalCard.seeker_id == seeker.id)
        )
        card = card_res.scalars().first()
        assert card.decision == "rejected"

        # Verify package cancelled
        pkg_res = await emergency_session.execute(
            select(ApplicationPackage).where(ApplicationPackage.seeker_id == seeker.id)
        )
        pkg = pkg_res.scalars().first()
        assert pkg.status == "cancelled"

        # Verify opportunity reverted
        opp_res = await emergency_session.execute(
            select(Opportunity).where(Opportunity.seeker_id == seeker.id)
        )
        opp = opp_res.scalars().first()
        assert opp.status == "saved"
        assert opp.dismiss_reason == "emergency_stopped"

        # Verify ActionLedger audit record
        ledger_res = await emergency_session.execute(
            select(ActionLedger).where(ActionLedger.action_type == "emergency_stop")
        )
        ledger = ledger_res.scalars().first()
        assert ledger is not None
        assert ledger.actor == "user"
        assert ledger.details["cancelled_submissions"] == 1

        # A stop is not an event the manifest declares, so nothing is announced
        assert (await emergency_session.execute(select(OutboxEvent))).scalars().all() == []

        # -----------------------------------------------------------------
        # 2. STATUS CHECK AFTER PURGE
        # -----------------------------------------------------------------
        status_paused = await client.get("/v1/emergency/status")
        assert status_paused.status_code == 200
        paused_data = status_paused.json()
        assert paused_data["status"] == "paused"
        assert paused_data["pending_submissions"] == 0
        assert paused_data["pending_cards"] == 0

        # -----------------------------------------------------------------
        # 3. RESUME OPERATIONS
        # -----------------------------------------------------------------
        resume_resp = await client.post("/v1/emergency/resume")
        assert resume_resp.status_code == 200
        resume_data = resume_resp.json()
        assert resume_data["status"] == "active"

        # Check seeker status in DB
        seeker_res_active = await emergency_session.execute(
            select(Seeker).where(Seeker.user_id == "usr_emergency_tester_400")
        )
        assert seeker_res_active.scalars().first().status == "active"


@pytest.mark.asyncio
async def test_chat_turn_lexical_stop_interception(test_chat_app, emergency_session):
    transport = ASGITransport(app=test_chat_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=bearer("usr_emergency_tester_400")) as client:
        # 1. Send Persian stop command
        turn_stop = await client.post(
            "/v1/chat/turns",
            json={"message": "بس کن", "locale": "fa"},
        )
        assert turn_stop.status_code == 200
        data_stop = turn_stop.json()
        assert "جویا متوقف شد" in data_stop["reply_text"]
        assert "/resume" in data_stop["reply_text"]

        # 2. Send English stop command
        turn_stop_en = await client.post(
            "/v1/chat/turns",
            json={"message": "/stop", "locale": "en"},
        )
        assert turn_stop_en.status_code == 200
        data_stop_en = turn_stop_en.json()
        assert "Jooya is paused" in data_stop_en["reply_text"]

        # 3. Send Resume command
        turn_resume = await client.post(
            "/v1/chat/turns",
            json={"message": "ادامه بده", "locale": "fa"},
        )
        assert turn_resume.status_code == 200
        data_resume = turn_resume.json()
        assert "جویا دوباره کار می‌کند" in data_resume["reply_text"]

        # The words were acted on, not only answered
        rows = (await emergency_session.execute(select(ActionLedger))).scalars().all()
        assert [r.action_type for r in rows] == [
            "emergency_stop",
            "emergency_stop",
            "operations_resumed",
        ]
        sub = (await emergency_session.execute(select(ApplicationSubmission))).scalars().one()
        assert sub.status == "cancelled"

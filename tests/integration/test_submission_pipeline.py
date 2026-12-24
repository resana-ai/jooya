import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from jooya_agent.models.opportunity import Opportunity
from jooya_api.main import app
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.seeker import Seeker
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.db.session import Base, get_db_session
from py_common.events.outbox import OutboxEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from support import bearer


@pytest.fixture
async def apply_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        # Seed seeker
        seeker = Seeker(
            user_id="usr_submission_tester_300",
            status="active",
            autonomy_level="act_with_approval",
            daily_cap=5,
            intake_state={"skills": ["Python", "FastAPI", "PostgreSQL", "Docker"]},
        )
        session.add(seeker)
        await session.flush()

        # Seed verified user facts
        fact1 = UserFact(
            user_id=seeker.user_id,
            category="skill",
            content="تسلط کامل بر Python و معماری میکروسرویس با FastAPI",
            source="user_explicit",
        )
        fact2 = UserFact(
            user_id=seeker.user_id,
            category="skill",
            content="تجربه کار با دیتابیس PostgreSQL و ابزارهای کانتینرسازی Docker",
            source="user_explicit",
        )
        fact3 = UserFact(
            user_id=seeker.user_id,
            category="experience",
            content="بیش از ۵ سال سابقه توسعه سامانه‌های مقیاس‌پذیر سازمانی",
            source="resume_parser",
        )
        session.add_all([fact1, fact2, fact3])

        # Seed 2 Opportunities
        opp1 = Opportunity(
            seeker_id=seeker.id,
            source="core_search",
            org_id="org_digikala",
            job_posting_id="post_digikala_01",
            cluster_key="clk_digikala_01",
            company_name="دیجی‌کالا",
            company_domain="digikala.com",
            title="Senior Backend Engineer",
            city="تهران",
            match_score=95,
            strengths=["Python", "PostgreSQL"],
            gaps=["Kubernetes"],
            raw_posting={
                "title": "Senior Backend Engineer",
                "requirements": ["Python", "FastAPI", "Docker", "PostgreSQL"],
            },
        )
        opp2 = Opportunity(
            seeker_id=seeker.id,
            source="core_search",
            job_posting_id="post_divar_02",
            cluster_key="clk_divar_02",
            company_name="دیوار",
            company_domain="divar.ir",
            title="Python Tech Lead",
            city="تهران",
            match_score=88,
            strengths=["Python", "FastAPI"],
            gaps=["Kafka"],
            raw_posting={
                "title": "Python Tech Lead",
                "requirements": ["Python", "FastAPI"],
            },
        )
        session.add_all([opp1, opp2])
        await session.commit()

        yield session

    await engine.dispose()


@pytest.fixture
def apply_app(apply_session):
    async def override_db():
        yield apply_session

    app.dependency_overrides[get_db_session] = override_db
    yield app
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_full_application_submission_pipeline(apply_app, apply_session, core):
    transport = ASGITransport(app=apply_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=bearer("usr_submission_tester_300")) as client:
        # Retrieve opp1 id
        res = await apply_session.execute(
            select(Opportunity).where(Opportunity.company_name == "دیجی‌کالا")
        )
        opp1 = res.scalars().first()
        opp1_id = opp1.id

        # Retrieve opp2 id
        res2 = await apply_session.execute(
            select(Opportunity).where(Opportunity.company_name == "دیوار")
        )
        opp2 = res2.scalars().first()
        opp2_id = opp2.id

        # -------------------------------------------------------------
        # STEP 1: Prepare application package for Opportunity 1
        # -------------------------------------------------------------
        prep_resp = await client.post(
            "/v1/packages/prepare",
            json={"opportunity_id": str(opp1_id), "channel": "resana_apply"},
        )
        assert prep_resp.status_code == 201
        card1_data = prep_resp.json()

        card1_id = card1_data["id"]
        pkg1_id = card1_data["package_id"]
        assert card1_data["decision"] == "pending"
        assert card1_data["package"] is not None
        assert len(card1_data["package"]["fact_lock_provenance"]) >= 2
        assert "دیجی‌کالا" in card1_data["package"]["cover_letter"]

        # Check ActionLedger for preparation
        ledger_res = await apply_session.execute(
            select(ActionLedger).where(ActionLedger.action_type == "package_prepared")
        )
        prep_ledger = ledger_res.scalars().first()
        assert prep_ledger is not None
        assert prep_ledger.actor == "agent"
        assert prep_ledger.target_id == str(opp1_id)

        # -------------------------------------------------------------
        # STEP 2: List pending approval cards
        # -------------------------------------------------------------
        pending_resp = await client.get("/v1/approvals/pending")
        assert pending_resp.status_code == 200
        pending_list = pending_resp.json()
        assert len(pending_list) == 1
        assert pending_list[0]["id"] == card1_id

        # -------------------------------------------------------------
        # STEP 3: Candidate edits cover letter & Approves package 1
        # -------------------------------------------------------------
        edited_letter = "نسخه ویرایش شده توسط متقاضی با تأکید بیشتر بر توسعه سامانه‌ها."
        decision_resp = await client.post(
            f"/v1/approvals/{card1_id}/decision",
            json={
                "decision": "approved",
                "edited_cover_letter": edited_letter,
                "confirm": pending_list[0]["confirm"],
            },
        )
        assert decision_resp.status_code == 200
        decision_data = decision_resp.json()

        assert decision_data["card_id"] == card1_id
        assert decision_data["decision"] == "approved"
        assert decision_data["status"] == "submitted"
        assert decision_data["dispatched"] is True
        assert decision_data["external_id"] == "mapp_1"  # the id Core gave it

        # Core got the letter the person approved, with a consent for that employer alone
        [grant] = core.called("POST", "/grants")
        assert (grant["org_id"], grant["user_id"]) == ("org_digikala", "usr_submission_tester_300")
        [sent] = core.called("POST", "/applications")
        assert sent["note"] == edited_letter
        assert sent["job_id"] == "post_digikala_01"
        assert sent["grant_id"] == "grant_1"

        # Verify Database Updates for Approved Package & Submission
        pkg_res = await apply_session.execute(
            select(ApplicationPackage).where(ApplicationPackage.id == uuid.UUID(pkg1_id))
        )
        pkg = pkg_res.scalars().first()
        assert pkg.status == "approved"
        assert pkg.cover_letter == edited_letter

        sub_res = await apply_session.execute(
            select(ApplicationSubmission).where(ApplicationSubmission.package_id == uuid.UUID(pkg1_id))
        )
        submission = sub_res.scalars().first()
        assert submission.status == "submitted"
        assert submission.submitted_at is not None

        # Verify ActionLedger audit for approval
        app_ledger_res = await apply_session.execute(
            select(ActionLedger).where(ActionLedger.action_type == "submission_approved")
        )
        app_ledger = app_ledger_res.scalars().first()
        assert app_ledger is not None
        assert app_ledger.actor == "user"
        assert app_ledger.channel == "resana_apply"
        dispatched = (
            await apply_session.execute(
                select(ActionLedger).where(ActionLedger.action_type == "submission_dispatched")
            )
        ).scalars().one()
        assert dispatched.policy_receipt == {
            "approval_id": card1_id,
            "core_application_id": "mapp_1",
        }

        # Verify CloudEvent Transactional Outbox emission
        outbox_res = await apply_session.execute(
            select(OutboxEvent).where(OutboxEvent.event_type == "jooya.application.submitted")
        )
        outbox_event = outbox_res.scalars().first()
        assert outbox_event is not None
        assert outbox_event.aggregate_type == "application"
        assert outbox_event.aggregate_id == str(submission.id)
        payload = json.loads(outbox_event.payload)
        assert payload["application_id"] == str(submission.id)
        assert payload["core_application_id"] == "mapp_1"
        assert payload["approval_id"] == card1_id
        assert payload["channel"] == "resana_apply"

        # -------------------------------------------------------------
        # STEP 4: Prepare package 2 and test Candidate Rejection
        # -------------------------------------------------------------
        prep_resp2 = await client.post(
            "/v1/packages/prepare",
            json={"opportunity_id": str(opp2_id), "channel": "assisted"},
        )
        assert prep_resp2.status_code == 201
        card2_id = prep_resp2.json()["id"]

        reject_resp = await client.post(
            f"/v1/approvals/{card2_id}/decision",
            json={"decision": "rejected"},
        )
        assert reject_resp.status_code == 200
        reject_data = reject_resp.json()
        assert reject_data["decision"] == "rejected"
        assert reject_data["dispatched"] is False
        assert reject_data["status"] == "cancelled"

        # Verify Submission 2 is cancelled
        sub2_res = await apply_session.execute(
            select(ApplicationSubmission).where(
                ApplicationSubmission.package_id == uuid.UUID(prep_resp2.json()["package_id"])
            )
        )
        sub2 = sub2_res.scalars().first()
        assert sub2.status == "cancelled"

        # Verify no pending cards left
        pending_resp_final = await client.get("/v1/approvals/pending")
        assert pending_resp_final.status_code == 200
        assert len(pending_resp_final.json()) == 0

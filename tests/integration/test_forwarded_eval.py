"""
Integration Tests — Forwarded Opportunity Evaluation Pipeline — T063 [US6]

Independent Test Scenario (from tasks.md):
  "Forward a raw Telegram channel job posting to the bot, verify extracted title
   and requirements within 15 seconds, and verify assisted apply package creation
   if contact is a personal ID."

Tests:
  1. Full forwarded evaluation pipeline: raw Telegram payload -> extraction ->
     match rationale -> personal contact detection -> Assisted Apply kit generation.
  2. Latency verification: ensures evaluation finishes well within 15 seconds (FR-027, SC-006).
  3. External URL evaluation pipeline with allowlist domain validation and corporate contact routing.
  4. HTTP endpoint integration test: POST /v1/opportunities/evaluate-external.
"""

from __future__ import annotations

import time

import pytest
from jooya_agent.hunt.dedup import compute_cluster_key
from jooya_agent.hunt.url_parser import JobUrlParser
from jooya_agent.matching.explainer import compute_match_rationale
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.seeker import Seeker
from jooya_apply.adapters.assisted import AssistedApplyAdapter, PersonalContactDetector
from jooya_chat.forwarding.extractor import ForwardedPostExtractor
from support import bearer

# ---------------------------------------------------------------------------
# Pipeline Integration Test: Forwarded Telegram Posting with Personal ID
# ---------------------------------------------------------------------------

class TestForwardedOpportunityPipeline:
    @pytest.mark.asyncio
    async def test_forwarded_telegram_post_eval_and_assisted_apply(self):
        """
        Independent Test: Forward raw Telegram job posting, verify extracted title
        and requirements in < 15 seconds, and verify Assisted Apply package creation
        when personal recruiter handle is detected.
        """
        start_time = time.time()

        raw_telegram_message = {
            "message_id": 9012,
            "forward_origin": {
                "type": "channel",
                "chat": {
                    "id": -1001122334455,
                    "title": "فرصت‌های شغلی تهران",
                    "username": "tehran_tech_jobs",
                },
                "message_id": 4321,
            },
            "text": """
            🚀 استخدام فوری: توسعه‌دهنده ارشد پایتون (Senior Python Developer)
            🏢 شرکت: اسنپ فود (SnappFood)
            📍 محل کار: تهران (امکان دورکاری / Remote)
            💰 حقوق پیشنهادی: ۷۰ میلیون تومان

            الزامات و مهارت‌های کلیدی:
            - تسلط عمیق بر پایتون و فریم‌ورک FastAPI
            - تجربه کاری موفق با داکر (Docker) و کوبرنتیز (Kubernetes)
            - تسلط بر PostgreSQL و دیتابیس‌های توزیع‌شده
            - آشنایی با پیام‌رسان‌های صف‌بندی مانند Kafka

            📩 جهت ارسال رزومه لطفاً مستقیماً با آیدی تلگرام کارشناس جذب ارتباط برقرار فرمایید:
            آیدی تلگرام: @snapp_recruiter_sara
            شماره هماهنگی واتساپ: 09129876543
            """,
        }

        # Step 1: Extract forwarded metadata
        forward_info = ForwardedPostExtractor.extract_from_telegram_payload(raw_telegram_message)
        assert forward_info.is_forwarded is True
        assert forward_info.channel_source == "@tehran_tech_jobs"

        # Step 2: Parse job posting details
        parsed_posting = ForwardedPostExtractor.parse_job_text(
            forward_info.text,
            source_info=forward_info,
        )

        assert "پایتون" in parsed_posting.title or "Python" in parsed_posting.title
        assert "اسنپ" in parsed_posting.company_name or "Snapp" in parsed_posting.company_name
        assert parsed_posting.remote_type == "remote"
        assert len(parsed_posting.requirements) >= 3
        assert "@snapp_recruiter_sara" in parsed_posting.contacts

        # Step 3: Candidate profile matching
        candidate_skills = ["Python", "FastAPI", "PostgreSQL", "Docker"]
        target_roles = ["Senior Python Developer", "Backend Engineer"]

        match_score, strengths, gaps = compute_match_rationale(
            candidate_skills=candidate_skills,
            target_roles=target_roles,
            posting=parsed_posting.to_dict(),
        )

        assert match_score >= 70
        assert len(strengths) == 2
        assert len(gaps) == 1

        # Step 4: Personal contact detection & Assisted Apply routing (FR-028)
        contact_res = PersonalContactDetector.analyze_contacts(
            contacts=parsed_posting.contacts,
            text=parsed_posting.raw_text,
        )

        assert contact_res.has_personal_contact is True
        assert contact_res.primary_personal_contact == "@snapp_recruiter_sara"
        assert contact_res.recommended_channel == "assisted"

        # Step 5: Assisted Apply kit generation
        kit = AssistedApplyAdapter.assemble_package(
            title=parsed_posting.title,
            company_name=parsed_posting.company_name,
            contact_target=contact_res.primary_personal_contact,
            contact_type=contact_res.contact_type,
            resume_asset_id="asset_resume_tailored_pdf_123",
        )

        assert kit.automated_dispatch_blocked is True
        assert "@snapp_recruiter_sara" in kit.intro_message_fa or "@snapp_recruiter_sara" in kit.instructions_fa[2]
        assert len(kit.instructions_fa) >= 3

        # Step 6: Verify total evaluation time is well under 15 seconds (FR-027 SLA)
        elapsed_seconds = time.time() - start_time
        assert elapsed_seconds < 15.0, f"Evaluation exceeded 15s SLA: {elapsed_seconds:.2f}s"


# ---------------------------------------------------------------------------
# External Job URL Evaluation Pipeline Test
# ---------------------------------------------------------------------------

class TestUrlEvaluationPipeline:
    @pytest.mark.asyncio
    async def test_external_url_corporate_routing(self):
        """
        Tests URL evaluation pipeline for an allowlisted portal with corporate apply email.
        """
        start_time = time.time()
        url = "https://jobinja.ir/companies/cafebazaar/jobs/backend-engineer"
        mock_html = """
        <html>
        <head>
            <title>Senior Python Engineer | کافه بازار</title>
            <meta property="og:title" content="Senior Python Engineer - کافه بازار" />
            <meta property="og:site_name" content="کافه بازار" />
            <meta property="og:description" content="Hiring Python engineer with FastAPI, Kafka, and PostgreSQL in Tehran." />
        </head>
        <body>
            <p>Requirements: Python, FastAPI, Docker, PostgreSQL, Kafka</p>
            <a href="mailto:jobs@cafebazaar.ir">Send Resume</a>
        </body>
        </html>
        """

        parser = JobUrlParser()
        posting, val_res = await parser.parse_url(url, html_content=mock_html)

        assert val_res.is_valid is True
        assert posting is not None
        assert "Senior Python Engineer" in posting.title
        assert "کافه بازار" in posting.company_name

        # Match score
        candidate_skills = ["Python", "FastAPI", "Docker"]
        target_roles = ["Senior Python Engineer"]
        match_score, strengths, gaps = compute_match_rationale(
            candidate_skills=candidate_skills,
            target_roles=target_roles,
            posting=posting.to_dict(),
        )

        assert match_score >= 70

        # Contact check: only corporate URL/email -> should NOT force assisted apply
        contact_res = PersonalContactDetector.analyze_contacts(posting.contacts)
        assert contact_res.has_personal_contact is False

        # Cluster key determinism
        ck1 = compute_cluster_key(posting.company_name, posting.title, posting.city)
        ck2 = compute_cluster_key(posting.company_name, posting.title, posting.city)
        assert ck1 == ck2

        elapsed = time.time() - start_time
        assert elapsed < 15.0


# ---------------------------------------------------------------------------
# HTTP API Endpoint Integration Test
# ---------------------------------------------------------------------------

class TestEvaluateExternalApiEndpoint:
    @pytest.mark.asyncio
    async def test_evaluate_external_posting_endpoint(self, api, db):
        """
        Test POST /v1/opportunities/evaluate-external with text payload.
        """
        payload = {
            "text": """
            استخدام برنامه‌نویس ارشد جنگو و پایتون
            شرکت: دیجی‌کالا
            مهارت‌ها: Python, Django, Docker, PostgreSQL
            ارسال رزومه به @digikala_recruiter
            """,
            "platform": "telegram",
            "channel_source": "@tech_channels",
            "save_as_opportunity": False,
        }

        async with db() as session:
            seeker = Seeker(
                user_id="test_user",
                status="active",
                intake_state={"skills": ["Python", "Django", "PostgreSQL"]},
            )
            session.add(seeker)
            await session.flush()
            session.add(HuntCriteria(seeker_id=seeker.id, target_roles=["Python Developer"]))
            await session.commit()

        res = await api.post(
            "/v1/opportunities/evaluate-external", json=payload, headers=bearer("test_user")
        )

        assert res.status_code == 200
        data = res.json()
        assert "پایتون" in data["title"] or "جنگو" in data["title"]
        assert "دیجی‌کالا" in data["company_name"]
        assert data["match_score"] >= 60
        assert len(data["strengths"]) == 2
        assert len(data["gaps"]) == 1
        assert data["has_personal_contact"] is True
        assert data["recommended_channel"] == "assisted"
        assert data["assisted_package"] is not None
        assert data["evaluation_duration_ms"] >= 0
        assert data["opportunity_id"] is None  # save_as_opportunity was false

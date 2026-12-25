"""
Unit Tests — Telegram & Bale Forwarded Message Parsing — T062 [US6]

Tests:
  - ForwardedPostExtractor extraction from Telegram 7.0+ and legacy payloads.
  - ForwardedPostExtractor extraction from Bale payloads.
  - Persian and English job text parsing (title, company, requirements, contacts, location, remote).
  - PersonalContactDetector identifying personal recruiter accounts vs corporate channels.
  - JobUrlParser allowlist domain validation and SSRF security guards.
"""

from __future__ import annotations

import pytest
from jooya_agent.hunt.url_parser import JobUrlParser
from jooya_apply.adapters.assisted import PersonalContactDetector
from jooya_chat.forwarding.extractor import (
    ForwardedMessageInfo,
    ForwardedPostExtractor,
)

# ---------------------------------------------------------------------------
# Telegram & Bale Payload Extraction Tests
# ---------------------------------------------------------------------------

class TestForwardedPayloadExtraction:
    def test_telegram_legacy_forward_from_chat(self):
        payload = {
            "message_id": 1001,
            "forward_from_chat": {
                "id": -1001234567890,
                "title": "کانال استخدام برنامه‌نویسان",
                "username": "tech_jobs_iran",
                "type": "channel",
            },
            "forward_from_message_id": 555,
            "forward_date": 1729000000,
            "text": "استخدام برنامه‌نویس پایتون در شرکت اسنپ",
        }

        info = ForwardedPostExtractor.extract_from_telegram_payload(payload)

        assert info.is_forwarded is True
        assert info.channel_source == "@tech_jobs_iran"
        assert info.channel_title == "کانال استخدام برنامه‌نویسان"
        assert info.message_id == "555"
        assert info.platform == "telegram"
        assert "استخدام" in info.text

    def test_telegram_modern_forward_origin_channel(self):
        payload = {
            "message_id": 2002,
            "forward_origin": {
                "type": "channel",
                "chat": {
                    "id": -1009876543210,
                    "title": "Iran Python Community Jobs",
                    "username": "iran_python_jobs",
                },
                "message_id": 789,
                "date": 1729001122,
            },
            "text": "Position: Senior Backend Engineer\nCompany: Digikala",
        }

        info = ForwardedPostExtractor.extract_from_telegram_payload(payload)

        assert info.is_forwarded is True
        assert info.channel_source == "@iran_python_jobs"
        assert info.channel_title == "Iran Python Community Jobs"
        assert info.message_id == "789"
        assert info.forward_date is not None

    def test_telegram_non_forwarded_message(self):
        payload = {
            "message_id": 3003,
            "text": "سلام، من دنبال کار می‌گردم.",
        }

        info = ForwardedPostExtractor.extract_from_telegram_payload(payload)

        assert info.is_forwarded is False
        assert info.channel_source is None
        assert info.message_id == "3003"

    def test_bale_forward_extraction(self):
        payload = {
            "message_id": 4004,
            "forward_from_chat": {
                "id": 888777,
                "title": "فرصت‌های شغلی فاوا",
                "username": "ict_jobs_bale",
            },
            "text": "استخدام مهندس نرم‌افزار",
        }

        info = ForwardedPostExtractor.extract_from_bale_payload(payload)

        assert info.is_forwarded is True
        assert info.channel_source == "@ict_jobs_bale"
        assert info.platform == "bale"


# ---------------------------------------------------------------------------
# Job Text Parsing Tests (Persian & English)
# ---------------------------------------------------------------------------

class TestJobTextParsing:
    def test_parse_persian_forwarded_posting(self):
        raw_text = """
        استخدام: برنامه‌نویس ارشد پایتون
        شرکت: دیجی‌کالا
        موقعیت: تهران (هیبرید)
        حقوق: ۶۰ میلیون تومان

        نیازمندی‌ها:
        - تسلط کامل بر Python و فریمورک FastAPI
        - تجربه کار با Docker و PostgreSQL
        - آشنایی با Redis و معماری Microservices

        ارسال رزومه به تلگرام: @recruiter_maryam یا jobs@digikala.com
        شماره تماس: 09121234567
        """

        source_info = ForwardedMessageInfo(
            text=raw_text,
            channel_source="@tech_jobs",
            platform="telegram",
            is_forwarded=True,
        )

        posting = ForwardedPostExtractor.parse_job_text(raw_text, source_info=source_info)

        assert "پایتون" in posting.title
        assert "دیجی‌کالا" in posting.company_name
        assert "تهران" == posting.city
        assert posting.remote_type == "hybrid"
        assert posting.salary_amount == 600_000_000  # 60m Tomans = 600m Rials

        # Requirements extraction
        reqs_lower = [r.lower() for r in posting.requirements]
        assert any("python" in r for r in reqs_lower)
        assert any("fastapi" in r for r in reqs_lower)
        assert any("docker" in r for r in reqs_lower)
        assert any("postgresql" in r for r in reqs_lower)

        # Contacts extraction
        assert "@recruiter_maryam" in posting.contacts
        assert "jobs@digikala.com" in posting.contacts
        assert "09121234567" in posting.contacts

    def test_parse_english_job_posting(self):
        raw_text = """
        Role: Senior Software Engineer (Python/Go)
        Company: Snapp
        Location: Remote

        Tech Stack:
        * Python
        * Go
        * Kubernetes
        * Kafka
        * Redis

        Please email your CV to talent@snapp.cab or contact @snapp_hr
        """

        posting = ForwardedPostExtractor.parse_job_text(raw_text)

        assert "Senior Software Engineer" in posting.title
        assert "Snapp" in posting.company_name
        assert posting.remote_type == "remote"
        assert "talent@snapp.cab" in posting.contacts
        assert "@snapp_hr" in posting.contacts

        reqs = set(posting.requirements)
        assert "Python" in reqs
        assert "Kubernetes" in reqs
        assert "Kafka" in reqs

    def test_parse_unstructured_posting_clean_fallbacks(self):
        raw_text = "به یک همکار برای توسعه وب با زبان پایتون و جنگو نیازمندیم. تماس: hr@example.com"

        posting = ForwardedPostExtractor.parse_job_text(raw_text)

        assert posting.title != ""
        assert posting.company_name != ""
        assert "Python" in posting.requirements or "Django" in posting.requirements
        assert "hr@example.com" in posting.contacts


# ---------------------------------------------------------------------------
# Personal Contact Detector Tests (FR-028)
# ---------------------------------------------------------------------------

class TestPersonalContactDetector:
    def test_detects_personal_telegram_handle(self):
        contacts = ["@recruiter_ali", "jobs@company.com"]
        res = PersonalContactDetector.analyze_contacts(contacts)

        assert res.has_personal_contact is True
        assert res.primary_personal_contact == "@recruiter_ali"
        assert res.contact_type == "telegram"
        assert res.recommended_channel == "assisted"
        assert "@recruiter_ali" in (res.refusal_reason or "")

    def test_detects_personal_phone_number(self):
        contacts = ["09123456789"]
        res = PersonalContactDetector.analyze_contacts(contacts)

        assert res.has_personal_contact is True
        assert res.primary_personal_contact == "09123456789"
        assert res.contact_type == "phone"
        assert res.recommended_channel == "assisted"

    def test_corporate_email_only_does_not_route_to_assisted(self):
        contacts = ["careers@digikala.com"]
        res = PersonalContactDetector.analyze_contacts(contacts)

        assert res.has_personal_contact is False
        assert res.recommended_channel == "email"

    def test_official_bot_not_classified_as_personal_messenger(self):
        contacts = ["@digikala_careers_bot", "hr@digikala.com"]
        res = PersonalContactDetector.analyze_contacts(contacts)

        # Official bot should not trigger personal contact restriction
        assert res.has_personal_contact is False


# ---------------------------------------------------------------------------
# Job URL Parser & SSRF Security Tests (T065)
# ---------------------------------------------------------------------------

class TestJobUrlParser:
    def test_valid_allowlisted_domains(self):
        valid_urls = [
            "https://jobinja.ir/companies/snapp/jobs/1234",
            "https://quera.org/magnet/job/5678",
            "https://careers.digikala.com/positions/senior-python",
            "https://www.linkedin.com/jobs/view/9999",
            "https://github.com/company/repo",
        ]

        for url in valid_urls:
            val = JobUrlParser.validate_url(url)
            assert val.is_valid is True, f"Expected valid for {url}, got: {val.error_reason}"

    def test_rejects_unapproved_domains(self):
        invalid_urls = [
            "https://evil-hacker.com/jobs",
            "https://unknown-portal.xyz/apply",
            "https://jobinja.ir.attacker.com/fake-job",  # Subdomain trick
        ]

        for url in invalid_urls:
            val = JobUrlParser.validate_url(url)
            assert val.is_valid is False
            assert "not in the approved" in (val.error_reason or "")

    def test_ssrf_rejection_private_ips_and_localhost(self):
        ssrf_targets = [
            "http://127.0.0.1:8000/jobs",
            "http://localhost/jobs",
            "http://10.0.0.1/admin",
            "http://192.168.1.1/secret",
            "http://169.254.169.254/metadata",
        ]

        for url in ssrf_targets:
            val = JobUrlParser.validate_url(url)
            assert val.is_valid is False
            assert "prohibited" in (val.error_reason or "") or "not in the approved" in (val.error_reason or "")

    @pytest.mark.asyncio
    async def test_parse_url_html_metadata(self):
        url = "https://jobinja.ir/companies/digikala/jobs/123"
        html = """
        <html>
        <head>
            <title>Senior Backend Developer | دیجی‌کالا</title>
            <meta property="og:title" content="Senior Backend Developer" />
            <meta property="og:site_name" content="دیجی‌کالا" />
            <meta property="og:description" content="We are hiring a Senior Python Engineer with FastAPI and Docker experience." />
        </head>
        <body>
            <p>Requirements: Python, FastAPI, Docker, PostgreSQL, Redis</p>
        </body>
        </html>
        """

        parser = JobUrlParser()
        posting, val_res = await parser.parse_url(url, html_content=html)

        assert val_res.is_valid is True
        assert posting is not None
        assert "Senior Backend Developer" in posting.title
        assert "دیجی‌کالا" in posting.company_name
        assert "Python" in posting.requirements
        assert "FastAPI" in posting.requirements

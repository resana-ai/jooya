"""
Integration tests for Sandboxed Browser Runner — T082 [US9]

Validates:
  - FR-035: Sandboxed execution only on allowlisted domains, rejection of unauthorized domains.
  - FR-036: Pre-submission visual approval screenshot generation with credential masking and receipt capture.
  - FR-037: Deterministic halting on sensitive questions (military, marital, salary) and unknown required fields.
  - FR-038: Automated obstacle detection (CAPTCHA, login wall) converting tasks to Assisted Apply without bypass.
"""

import pytest
from jooya_browser.runner.field_mapper import FormField
from jooya_browser.runner.sandbox import SandboxedBrowserRunner
from jooya_browser.runner.screenshots import ScreenshotCapturer

PAGE = b"\x89PNG a picture the browser took"


@pytest.fixture
def runner():
    """Provides a default SandboxedBrowserRunner instance."""
    return SandboxedBrowserRunner()


@pytest.fixture
def candidate_facts():
    """Verified candidate profile facts from user intake."""
    return {
        "full_name": "سارا محمدی",
        "first_name": "سارا",
        "last_name": "محمدی",
        "email": "sara.mohammadi@example.com",
        "phone": "09123456789",
        "resume_path": "/var/data/resumes/sara_cv.pdf",
        "github_url": "https://github.com/saramohammadi",
        "linkedin_url": "https://linkedin.com/in/saramohammadi",
        "cover_letter": "مشتاق همکاری با تیم فنی شرکت شما هستم.",
    }


class TestSandboxedBrowserRunnerAllowlist:
    """FR-035: Disposable sandboxed contexts on allowlisted domains only."""

    @pytest.mark.asyncio
    async def test_rejects_unauthorized_external_domain(self, runner, candidate_facts):
        portal_url = "https://unauthorized-job-board.xyz/apply/123"
        fields = [
            FormField(name="full_name", label="نام و نام خانوادگی", field_type="text", required=True),
            FormField(name="email", label="ایمیل", field_type="email", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
        )

        assert result.status == "rejected_domain"
        assert result.disposed is True
        assert "not in the approved job portal allowlist" in result.error_message
        assert result.pre_submission_screenshot is None

    @pytest.mark.asyncio
    async def test_rejects_ssrf_and_internal_network_urls(self, runner, candidate_facts):
        internal_urls = [
            "http://169.254.169.254/latest/meta-data/",
            "http://localhost:8000/admin/apply",
            "http://10.0.0.1/careers",
        ]
        for url in internal_urls:
            result = await runner.prepare_application_form(
                portal_url=url,
                form_fields=[],
                candidate_facts=candidate_facts,
            )
            assert result.status == "rejected_domain"
            assert result.disposed is True

    @pytest.mark.asyncio
    async def test_submitting_to_unauthorized_domain_is_rejected(self, runner):
        result = await runner.submit_approved_application(
            portal_url="https://phishing-recruiter.net/submit",
            mapped_values={"name": "سارا"},
        )
        assert result.status == "rejected_domain"
        assert result.disposed is True
        assert result.receipt_screenshot is None


class TestObstacleDetectionAndAssistedApplyConversion:
    """FR-038: CAPTCHA and login wall conversion to Assisted Apply with zero automated bypass."""

    @pytest.mark.asyncio
    async def test_converts_google_recaptcha_to_assisted_apply(self, runner, candidate_facts):
        portal_url = "https://jobinja.ir/companies/techco/jobs/98765"
        html_with_recaptcha = """
        <html>
            <body>
                <h1>فرم ارسال رزومه</h1>
                <div class="g-recaptcha" data-sitekey="6Ld_sample_key"></div>
            </body>
        </html>
        """
        fields = [
            FormField(name="email", label="ایمیل", field_type="email", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
            html_content=html_with_recaptcha,
        )

        assert result.status == "converted_assisted"
        assert result.disposed is True
        assert result.assisted_apply_kit is not None
        assert result.assisted_apply_kit["obstacle_type"] == "captcha"
        assert "Google reCAPTCHA" in result.assisted_apply_kit["obstacle_name"]
        fa_instructions = result.assisted_apply_kit["instructions_fa"]
        assert any("کد امنیتی" in s for s in fa_instructions)
        en_instructions = result.assisted_apply_kit["instructions_en"]
        assert any("challenge" in s.lower() or "recaptcha" in s.lower() for s in en_instructions)
        assert result.pre_submission_screenshot is None

    @pytest.mark.asyncio
    async def test_converts_cloudflare_turnstile_to_assisted_apply(self, runner, candidate_facts):
        portal_url = "https://jobvision.ir/jobs/software-engineer"
        html_with_turnstile = """
        <html>
            <body>
                <div class="cf-turnstile" data-sitekey="0x4AAAAAA"></div>
            </body>
        </html>
        """
        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=[],
            candidate_facts=candidate_facts,
            html_content=html_with_turnstile,
        )

        assert result.status == "converted_assisted"
        assert result.assisted_apply_kit["obstacle_type"] == "captcha"
        assert "Cloudflare Turnstile" in result.assisted_apply_kit["obstacle_name"]

    @pytest.mark.asyncio
    async def test_converts_linkedin_login_wall_to_assisted_apply(self, runner, candidate_facts):
        portal_url = "https://linkedin.com/jobs/view/12345678"
        html_login_wall = """
        <html>
            <title>LinkedIn Login, Sign in | LinkedIn</title>
            <div id="login-form">Please sign in to apply</div>
        </html>
        """
        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=[],
            candidate_facts=candidate_facts,
            html_content=html_login_wall,
        )

        assert result.status == "converted_assisted"
        assert result.assisted_apply_kit["obstacle_type"] == "login_wall"
        fa_instructions = result.assisted_apply_kit["instructions_fa"]
        assert any("ورود" in s for s in fa_instructions)


class TestSensitiveInquiryHalting:
    """FR-037: Halt automation on unknown required fields or sensitive questions."""

    @pytest.mark.asyncio
    async def test_halts_when_military_status_is_inquired(self, runner, candidate_facts):
        portal_url = "https://jobinja.ir/companies/corporate/jobs/111"
        fields = [
            FormField(name="full_name", label="نام و نام خانوادگی", field_type="text", required=True),
            FormField(name="military_service", label="وضعیت نظام وظیفه", field_type="select", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
        )

        assert result.status == "halted_sensitive"
        assert result.disposed is True
        assert "نظام وظیفه" in result.sensitive_prompt_fa
        assert "military service" in result.sensitive_prompt_en.lower()
        assert result.pre_submission_screenshot is None

    @pytest.mark.asyncio
    async def test_halts_when_marital_status_is_inquired(self, runner, candidate_facts):
        portal_url = "https://karboom.net/jobs/data-analyst"
        fields = [
            FormField(name="marital_status", label="وضعیت تاهل", field_type="select", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
        )

        assert result.status == "halted_sensitive"
        assert "تاهل" in result.sensitive_prompt_fa
        assert "marital" in result.sensitive_prompt_en.lower()

    @pytest.mark.asyncio
    async def test_halts_when_salary_expectation_is_inquired(self, runner, candidate_facts):
        portal_url = "https://jobvision.ir/jobs/product-manager"
        fields = [
            FormField(name="salary", label="حقوق درخواستی", field_type="text", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
        )

        assert result.status == "halted_sensitive"
        assert "حقوق" in result.sensitive_prompt_fa
        assert "salary" in result.sensitive_prompt_en.lower()

    @pytest.mark.asyncio
    async def test_halts_on_unknown_required_field_without_verified_fact(self, runner, candidate_facts):
        portal_url = "https://jobinja.ir/companies/startup/jobs/444"
        fields = [
            FormField(name="custom_quiz_answer", label="پاسخ سوال اختصاصی شرکت", field_type="textarea", required=True),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
        )

        assert result.status == "halted_sensitive"
        assert "پاسخ سوال اختصاصی شرکت» در فرم الزامی" in result.sensitive_prompt_fa
        assert "required field" in result.sensitive_prompt_en.lower()


class TestVisualPreSubmissionAndSubmissionLifecycle:
    """FR-036: Pre-submission screenshot approval and post-approval submission receipt."""

    @pytest.mark.asyncio
    async def test_successful_preparation_generates_approval_screenshot(
        self, runner, candidate_facts
    ):
        portal_url = "https://jobinja.ir/companies/snapp/jobs/senior-dev"
        fields = [
            FormField(name="name", label="نام کامل", field_type="text", required=True),
            FormField(name="email", label="ایمیل", field_type="email", required=True),
            FormField(name="mobile", label="شماره موبایل", field_type="tel", required=True),
            FormField(name="resume", label="فایل رزومه", field_type="file", required=True),
            FormField(name="github", label="آدرس گیت‌هاب", field_type="text", required=False),
            FormField(name="cover_letter", label="انگیزه‌نامه", field_type="textarea", required=False),
        ]

        result = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
            page_screenshot=PAGE,
        )

        assert result.status == "prepared_for_approval"
        assert result.disposed is True
        assert result.mapped_fields_count >= 4
        assert result.pre_submission_screenshot is not None
        assert result.pre_submission_screenshot.is_pre_submission is True
        assert result.pre_submission_screenshot.image_bytes == PAGE

    @pytest.mark.asyncio
    async def test_without_a_real_page_there_is_nothing_to_approve(self, runner, candidate_facts):
        result = await runner.prepare_application_form(
            portal_url="https://jobinja.ir/companies/snapp/jobs/senior-dev",
            form_fields=[FormField(name="name", label="نام کامل", field_type="text", required=True)],
            candidate_facts=candidate_facts,
        )
        assert result.status == "preview_unavailable"
        assert result.pre_submission_screenshot is None
        for capture in (
            lambda: ScreenshotCapturer.capture_pre_submission("https://jobinja.ir", {}, b""),
            lambda: ScreenshotCapturer.capture_receipt("https://jobinja.ir", b""),
        ):
            with pytest.raises(ValueError, match="real page"):
                capture()

    def test_credential_masker_in_screenshot_capturer(self):
        """Verify credential and PII masking inside screenshot capturer."""
        fields_with_credentials = {
            "full_name": "سارا محمدی",
            "email": "sara@example.com",
            "national_id": "0012345678",
            "portal_password": "SuperSecretPassword123!",
            "auth_token": "bearer-token-abc123xyz",
        }

        screenshot = ScreenshotCapturer.capture_pre_submission(
            portal_url="https://jobinja.ir/apply",
            form_fields_summary=fields_with_credentials,
            raw_screenshot_bytes=PAGE,
        )

        assert screenshot.is_pre_submission is True
        assert screenshot.masked_fields_count == 3
        assert screenshot.masked_fields["portal_password"] == "••••••••••••"
        assert screenshot.masked_fields["auth_token"] == "••••••••••••"
        assert screenshot.masked_fields["national_id"] == "001****78"
        assert screenshot.masked_fields["full_name"] == "سارا محمدی"

    def test_receipt_is_the_sites_own_page(self):
        receipt = ScreenshotCapturer.capture_receipt("https://jobinja.ir/apply", PAGE)
        assert receipt.is_pre_submission is False
        assert receipt.receipt_identifier.startswith("RCPT-")
        assert receipt.image_bytes == PAGE

    @pytest.mark.asyncio
    async def test_end_to_end_prepare_and_submit_lifecycle(self, runner, candidate_facts):
        """prepare -> screenshot -> the person approves -> the form goes back to them to send.
        Jooya has no way to send it, so it must never answer 'submitted' or show a receipt."""
        portal_url = "https://jobvision.ir/jobs/fullstack-developer"
        fields = [
            FormField(name="full_name", label="نام و نام خانوادگی", field_type="text", required=True),
            FormField(name="email", label="ایمیل", field_type="email", required=True),
            FormField(name="phone", label="تلفن همراه", field_type="tel", required=True),
        ]
        prepared = await runner.prepare_application_form(
            portal_url=portal_url,
            form_fields=fields,
            candidate_facts=candidate_facts,
            page_screenshot=PAGE,
        )
        assert prepared.status == "prepared_for_approval"
        assert prepared.pre_submission_screenshot is not None

        values = {"full_name": candidate_facts["full_name"], "email": candidate_facts["email"]}
        result = await runner.submit_approved_application(portal_url=portal_url, mapped_values=values)
        assert result.status == "converted_assisted"
        assert result.receipt_screenshot is None
        assert result.assisted_apply_kit["values"] == values
        assert "Nothing was submitted" in result.error_message

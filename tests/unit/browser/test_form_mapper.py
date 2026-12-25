"""
Unit Tests — ATS Field Mapper, Sensitive Inquiry Detector & CAPTCHA Guard — T081 [US9]

Tests:
  - Deterministic ATS field mapping for Persian and English forms.
  - Sensitive inquiry detection (FR-037): military service, marital status, salary expectation, national ID.
  - Halting on unmapped required fields vs skipping optional unmapped fields.
  - CAPTCHA and login wall detection converting tasks to Assisted Apply (FR-038).
  - PII and password credential masking (FR-036).
"""

from __future__ import annotations

from jooya_browser.runner.captcha_guard import CaptchaGuard
from jooya_browser.runner.field_mapper import ATSFieldMapper, FormField
from jooya_browser.runner.screenshots import CredentialMasker

# ---------------------------------------------------------------------------
# ATS Field Mapping Tests
# ---------------------------------------------------------------------------

class TestATSFieldMapper:
    def test_maps_standard_persian_fields(self):
        fields = [
            FormField(id="f1", name="full_name", label="نام و نام خانوادگی", required=True),
            FormField(id="f2", name="email", label="پست الکترونیک", field_type="email", required=True),
            FormField(id="f3", name="phone", label="شماره موبایل", field_type="tel", required=True),
            FormField(id="f4", name="city", label="شهر محل سکونت", required=False),
            FormField(id="f5", name="resume", label="فایل رزومه", field_type="file", required=True),
        ]

        candidate_facts = {
            "full_name": "علی محمدی",
            "email": "ali@example.com",
            "phone": "09121234567",
            "city": "تهران",
            "resume_path": "/assets/resume.pdf",
        }

        plan = ATSFieldMapper.map_form_fields(fields, candidate_facts)

        assert plan.should_halt is False
        assert len(plan.mapped_fields) == 5
        assert len(plan.sensitive_inquiries) == 0

        mapped_dict = {mf.field.name: mf.value for mf in plan.mapped_fields}
        assert mapped_dict["full_name"] == "علی محمدی"
        assert mapped_dict["email"] == "ali@example.com"
        assert mapped_dict["phone"] == "09121234567"
        assert mapped_dict["city"] == "تهران"
        assert mapped_dict["resume"] == "/assets/resume.pdf"

    def test_maps_standard_english_fields(self):
        fields = [
            FormField(id="e1", name="name", label="Full Name", required=True),
            FormField(id="e2", name="email", label="Email Address", field_type="email", required=True),
            FormField(id="e3", name="linkedin", label="LinkedIn URL", required=False),
            FormField(id="e4", name="github", label="GitHub Profile", required=False),
        ]

        facts = {
            "name": "Sarah Connor",
            "email": "sarah@cyberdyne.com",
            "linkedin": "https://linkedin.com/in/sarah",
            "github": "https://github.com/sarah",
        }

        plan = ATSFieldMapper.map_form_fields(fields, facts)
        assert plan.should_halt is False
        assert len(plan.mapped_fields) == 4


# ---------------------------------------------------------------------------
# Sensitive Inquiry & Halt Tests (FR-037)
# ---------------------------------------------------------------------------

class TestSensitiveInquiryDetection:
    def test_halts_on_military_service_inquiry(self):
        fields = [
            FormField(id="m1", name="military_status", label="وضعیت نظام وظیفه", required=True),
            FormField(id="m2", name="email", label="ایمیل", field_type="email", required=True),
        ]
        facts = {"email": "test@example.com"}

        plan = ATSFieldMapper.map_form_fields(fields, facts)

        assert plan.should_halt is True
        assert len(plan.sensitive_inquiries) == 1
        inq = plan.sensitive_inquiries[0]
        assert inq.inquiry_type == "military_service"
        assert "نظام وظیفه" in inq.prompt_fa
        assert "military service" in inq.prompt_en.lower()

    def test_halts_on_marital_status_inquiry(self):
        fields = [
            FormField(id="m1", name="marital", label="وضعیت تاهل (مجرد/متاهل)", required=False),
        ]
        plan = ATSFieldMapper.map_form_fields(fields, {})

        assert plan.should_halt is True
        assert plan.sensitive_inquiries[0].inquiry_type == "marital_status"

    def test_halts_on_salary_expectation_inquiry(self):
        fields = [
            FormField(id="s1", name="salary", label="حقوق درخواستی به تومان", required=True),
        ]
        plan = ATSFieldMapper.map_form_fields(fields, {})

        assert plan.should_halt is True
        assert plan.sensitive_inquiries[0].inquiry_type == "salary_expectation"
        assert "حقوق درخواستی به تومان" in plan.sensitive_inquiries[0].prompt_fa

    def test_halts_on_unknown_required_field_without_verified_fact(self):
        """Unknown required fields must never be guessed (FR-037)."""
        fields = [
            FormField(id="u1", name="driver_license_id", label="شماره گواهینامه رانندگی", required=True),
        ]
        plan = ATSFieldMapper.map_form_fields(fields, {})

        assert plan.should_halt is True
        assert plan.sensitive_inquiries[0].inquiry_type == "unknown_required"
        assert "شماره گواهینامه رانندگی» در فرم الزامی" in plan.sensitive_inquiries[0].prompt_fa

    def test_skips_unmapped_optional_fields_without_halting(self):
        """Optional unmapped fields can be safely omitted."""
        fields = [
            FormField(id="o1", name="personal_website", label="وبلاگ شخصی", required=False),
        ]
        plan = ATSFieldMapper.map_form_fields(fields, {})

        assert plan.should_halt is False
        assert len(plan.unmapped_optional_fields) == 1


# ---------------------------------------------------------------------------
# CAPTCHA & Login Wall Guard Tests (FR-038)
# ---------------------------------------------------------------------------

class TestCaptchaAndLoginWallGuard:
    def test_detects_google_recaptcha(self):
        html = '<div class="g-recaptcha" data-sitekey="6Ld..."></div>'
        res = CaptchaGuard.inspect_page_content(html, current_url="https://jobinja.ir/apply")

        assert res.obstacle_detected is True
        assert res.obstacle_type == "captcha"
        assert res.obstacle_name == "Google reCAPTCHA"
        assert res.route_to_assisted is True
        assert "کد امنیتی را دور نمی‌زند" in res.refusal_reason
        assert len(res.instructions_fa) >= 3

    def test_detects_cloudflare_turnstile(self):
        html = '<div class="cf-turnstile" data-sitekey="..."></div>'
        res = CaptchaGuard.inspect_page_content(html, current_url="https://quera.org/apply")

        assert res.obstacle_detected is True
        assert res.obstacle_type == "captcha"
        assert res.obstacle_name == "Cloudflare Turnstile"
        assert res.route_to_assisted is True

    def test_detects_persian_textual_captcha(self):
        html = '<label>لطفاً کد امنیتی داخل عکس را وارد نمایید:</label><input name="captcha"/>'
        res = CaptchaGuard.inspect_page_content(html)

        assert res.obstacle_detected is True
        assert res.obstacle_type == "captcha"

    def test_detects_linkedin_login_wall(self):
        url = "https://www.linkedin.com/checkpoint/lg/login-submit"
        res = CaptchaGuard.inspect_page_content("Please sign in to apply", current_url=url)

        assert res.obstacle_detected is True
        assert res.obstacle_type == "login_wall"
        assert res.route_to_assisted is True

    def test_clean_form_passes_without_obstacles(self):
        html = '<form action="/submit"><input name="email"/></form>'
        res = CaptchaGuard.inspect_page_content(html, current_url="https://jobinja.ir/jobs/1")

        assert res.obstacle_detected is False


# ---------------------------------------------------------------------------
# Credential Masker Tests (FR-036)
# ---------------------------------------------------------------------------

class TestCredentialMasker:
    def test_masks_password_inputs(self):
        masked_val, was_masked = CredentialMasker.mask_sensitive_value("user_password", "MySecretP@ss")
        assert was_masked is True
        assert masked_val == "••••••••••••"

    def test_masks_national_id(self):
        masked_val, was_masked = CredentialMasker.mask_sensitive_value("national_id", "0012345689")
        assert was_masked is True
        assert "001" in masked_val
        assert "89" in masked_val
        assert "****" in masked_val

    def test_preserves_standard_fields_unmasked(self):
        val, was_masked = CredentialMasker.mask_sensitive_value("full_name", "Farhad")
        assert was_masked is False
        assert val == "Farhad"

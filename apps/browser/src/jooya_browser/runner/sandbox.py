"""
ATS form planning for external job sites — T083 [US9]

No browser is driven yet. This module decides what a form run may do (allowed site, no CAPTCHA or
login wall, no sensitive question, every value from the person's facts) and never reports a page as
filled or sent when it was not: without a real screenshot there is nothing to approve, and
submitting always hands the application back to the person.

Enforces FR-035:
  "System MUST execute browser form automation only within disposable sandboxed
   browser contexts on allowlisted domains."

Orchestrates:
  1. Domain allowlist verification (SSRF & unauthorized portal protection).
  2. Pre-flight CAPTCHA and login wall inspection via CaptchaGuard (FR-038).
  3. Deterministic fact-locked field mapping via ATSFieldMapper (FR-037).
  4. Mandatory visual pre-submission screenshot via ScreenshotCapturer (FR-036).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from jooya_agent.hunt.url_parser import ALLOWLISTED_DOMAINS, JobUrlParser
from py_common.logging import get_logger

from jooya_browser.runner.captcha_guard import CaptchaGuard
from jooya_browser.runner.field_mapper import ATSFieldMapper, FormField
from jooya_browser.runner.screenshots import ScreenshotCapturer, ScreenshotCaptureResult

logger = get_logger("jooya_browser.runner.sandbox")


@dataclass
class BrowserAutomationResult:
    """Outcome of sandboxed browser preparation or submission run."""
    status: str  # 'prepared_for_approval', 'preview_unavailable', 'halted_sensitive', 'converted_assisted', 'rejected_domain', 'failed'
    portal_url: str
    mapped_fields_count: int = 0
    pre_submission_screenshot: Optional[ScreenshotCaptureResult] = None
    receipt_screenshot: Optional[ScreenshotCaptureResult] = None
    sensitive_prompt_fa: Optional[str] = None
    sensitive_prompt_en: Optional[str] = None
    assisted_apply_kit: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    disposed: bool = True
    duration_ms: int = 0
    executed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SandboxedBrowserRunner:
    """
    Executes ATS form automation within disposable, isolated browser contexts.
    """

    def __init__(
        self,
        allowlist: Optional[Set[str]] = None,
        timeout_seconds: float = 15.0,
    ):
        self.allowlist = allowlist or ALLOWLISTED_DOMAINS
        self.timeout_seconds = timeout_seconds

    def is_domain_allowed(self, url: str) -> bool:
        """Validate destination against approved portal allowlist (FR-035)."""
        val_res = JobUrlParser.validate_url(url)
        return val_res.is_valid and val_res.domain in self.allowlist

    async def prepare_application_form(
        self,
        portal_url: str,
        form_fields: List[FormField],
        candidate_facts: Dict[str, Any],
        html_content: Optional[str] = None,
        page_screenshot: Optional[bytes] = None,
    ) -> BrowserAutomationResult:
        """
        Check the site, the page's obstacles and its fields. ``page_screenshot`` is the picture a
        browser took of the filled form; without one the result is ``preview_unavailable``.
        """
        start_time = time.time()

        # Step 1: Validate Domain Allowlist (FR-035)
        if not self.is_domain_allowed(portal_url):
            logger.warning("Sandboxed runner rejected unauthorized domain", url=portal_url)
            duration_ms = int((time.time() - start_time) * 1000)
            return BrowserAutomationResult(
                status="rejected_domain",
                portal_url=portal_url,
                error_message="Destination domain is not in the approved job portal allowlist.",
                disposed=True,
                duration_ms=duration_ms,
            )

        try:
            # Step 3: Inspect for CAPTCHAs or Login Walls (FR-038)
            obstacle = CaptchaGuard.inspect_page_content(
                html_or_text=html_content or "",
                current_url=portal_url,
            )

            if obstacle.obstacle_detected:
                duration_ms = int((time.time() - start_time) * 1000)
                return BrowserAutomationResult(
                    status="converted_assisted",
                    portal_url=portal_url,
                    assisted_apply_kit={
                        "obstacle_type": obstacle.obstacle_type,
                        "obstacle_name": obstacle.obstacle_name,
                        "refusal_reason": obstacle.refusal_reason,
                        "instructions_fa": obstacle.instructions_fa,
                        "instructions_en": obstacle.instructions_en,
                        "portal_url": portal_url,
                    },
                    disposed=True,
                    duration_ms=duration_ms,
                )

            # Step 4: Deterministic Field Mapping & Sensitive Inquiry Detection (FR-037)
            plan = ATSFieldMapper.map_form_fields(form_fields, candidate_facts)

            if plan.should_halt:
                first_si = plan.sensitive_inquiries[0]
                duration_ms = int((time.time() - start_time) * 1000)
                return BrowserAutomationResult(
                    status="halted_sensitive",
                    portal_url=portal_url,
                    mapped_fields_count=len(plan.mapped_fields),
                    sensitive_prompt_fa=first_si.prompt_fa,
                    sensitive_prompt_en=first_si.prompt_en,
                    error_message=plan.halt_reason,
                    disposed=True,
                    duration_ms=duration_ms,
                )

            # Step 5: The person approves what they can see (FR-036)
            if not page_screenshot:
                return BrowserAutomationResult(
                    status="preview_unavailable",
                    portal_url=portal_url,
                    mapped_fields_count=len(plan.mapped_fields),
                    error_message="The form was not opened in a browser, so there is no preview to approve.",
                    disposed=True,
                    duration_ms=int((time.time() - start_time) * 1000),
                )
            populated_summary = {
                mf.field.label or mf.field.name: mf.value for mf in plan.mapped_fields
            }

            screenshot = ScreenshotCapturer.capture_pre_submission(
                portal_url=portal_url,
                form_fields_summary=populated_summary,
                raw_screenshot_bytes=page_screenshot,
            )

            duration_ms = int((time.time() - start_time) * 1000)

            logger.info(
                "Sandboxed form preparation completed",
                url=portal_url,
                mapped_fields=len(plan.mapped_fields),
                duration_ms=duration_ms,
            )

            return BrowserAutomationResult(
                status="prepared_for_approval",
                portal_url=portal_url,
                mapped_fields_count=len(plan.mapped_fields),
                pre_submission_screenshot=screenshot,
                disposed=True,  # Context disposed immediately
                duration_ms=duration_ms,
            )

        except Exception as exc:
            logger.error("Error in sandboxed form runner", error=type(exc).__name__, url=portal_url)
            duration_ms = int((time.time() - start_time) * 1000)
            return BrowserAutomationResult(
                status="failed",
                portal_url=portal_url,
                error_message="The form could not be prepared.",
                disposed=True,
                duration_ms=duration_ms,
            )

    async def submit_approved_application(
        self,
        portal_url: str,
        mapped_values: Dict[str, Any],
    ) -> BrowserAutomationResult:
        """
        Jooya cannot send a form on an external site. The approved values go back to the person as an
        assisted application; nothing is reported as submitted.
        """
        start_time = time.time()

        if not self.is_domain_allowed(portal_url):
            return BrowserAutomationResult(
                status="rejected_domain",
                portal_url=portal_url,
                error_message="Unauthorized domain",
                disposed=True,
            )

        duration_ms = int((time.time() - start_time) * 1000)

        return BrowserAutomationResult(
            status="converted_assisted",
            portal_url=portal_url,
            mapped_fields_count=len(mapped_values),
            assisted_apply_kit={
                "obstacle_type": "automation_unavailable",
                "portal_url": portal_url,
                "values": dict(mapped_values),
                "instructions_fa": ["آدرس آگهی را باز کنید.", "فرم را با این مقدارها پر کنید و خودتان بفرستید."],
                "instructions_en": ["Open the posting.", "Fill in the form with these values and send it yourself."],
            },
            error_message="Jooya does not send forms on external sites. Nothing was submitted.",
            disposed=True,
            duration_ms=duration_ms,
        )

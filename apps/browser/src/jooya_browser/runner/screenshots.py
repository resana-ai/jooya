"""
Pre-Submission & Receipt Screenshot Capturer with Credential Masking — T085 [US9]

Enforces FR-036:
  "System MUST capture and deliver pre-submission visual screenshots to the user
   for explicit approval before submitting any external form."

Features:
  1. Records full-page pre-submission pictures taken by a real browser.
  2. Masks sensitive credentials, passwords, and National IDs (PII protection).
  3. Records post-submission ATS confirmation receipts.
"""

from __future__ import annotations

import base64
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict

from py_common.logging import get_logger

logger = get_logger("jooya_browser.runner.screenshots")

# Default directory for persisted screenshot artifacts
SCREENSHOT_DIR = os.getenv("JOOYA_SCREENSHOT_DIR", "tmp/screenshots")


@dataclass
class ScreenshotCaptureResult:
    """Captured screenshot artifact with PII masking audit."""
    screenshot_id: uuid.UUID
    screenshot_type: str  # 'pre_submission', 'receipt'
    portal_url: str
    storage_path: str
    image_bytes: bytes
    masked_fields_count: int = 0
    masked_fields: Dict[str, Any] = field(default_factory=dict)
    approval_required: bool = True
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_pre_submission(self) -> bool:
        return self.screenshot_type == "pre_submission"

    @property
    def receipt_identifier(self) -> str:
        return f"RCPT-{str(self.screenshot_id)[:8].upper()}"

    @property
    def base64_image(self) -> str:
        return base64.b64encode(self.image_bytes).decode("ascii")


class CredentialMasker:
    """
    Masks passwords, national IDs, and sensitive tokens prior to screenshot capture.
    """

    @classmethod
    def mask_sensitive_value(cls, field_name: str, value: Any) -> tuple[Any, bool]:
        """Mask passwords or national IDs in form inputs."""
        if not value or not isinstance(value, str):
            return value, False

        fname = field_name.lower()

        # 1. Password fields
        if "pass" in fname or "secret" in fname or "token" in fname:
            return "••••••••••••", True

        # 2. National ID (10 digits)
        if re.search(r"national|melli|ssn|شناسنامه", fname):
            if len(value) >= 6:
                return f"{value[:3]}****{value[-2:]}", True
            return "******", True

        return value, False


class ScreenshotCapturer:
    """
    Captures visual proof of filled forms before submission and submission receipts.
    """

    @classmethod
    def capture_pre_submission(
        cls,
        portal_url: str,
        form_fields_summary: Dict[str, Any],
        raw_screenshot_bytes: bytes,
    ) -> ScreenshotCaptureResult:
        """
        Record the picture the browser took of the filled form, and the values with secrets masked.
        There is no picture without a page: an empty one is refused.
        """
        if not raw_screenshot_bytes:
            raise ValueError("a screenshot of the real page is required")
        masked_count = 0
        safe_fields: Dict[str, Any] = {}

        for k, v in form_fields_summary.items():
            masked_val, was_masked = CredentialMasker.mask_sensitive_value(k, v)
            safe_fields[k] = masked_val
            if was_masked:
                masked_count += 1

        screenshot_id = uuid.uuid4()
        storage_path = os.path.join(SCREENSHOT_DIR, f"pre_sub_{screenshot_id}.png")

        logger.info(
            "Pre-submission screenshot captured",
            screenshot_id=str(screenshot_id),
            portal_url=portal_url,
            masked_fields=masked_count,
        )

        return ScreenshotCaptureResult(
            screenshot_id=screenshot_id,
            screenshot_type="pre_submission",
            portal_url=portal_url,
            storage_path=storage_path,
            image_bytes=raw_screenshot_bytes,
            masked_fields_count=masked_count,
            masked_fields=safe_fields,
            approval_required=True,
        )

    @classmethod
    def capture_receipt(
        cls,
        portal_url: str,
        raw_screenshot_bytes: bytes,
    ) -> ScreenshotCaptureResult:
        """
        Record the picture the browser took of the site's own confirmation page.
        """
        if not raw_screenshot_bytes:
            raise ValueError("a screenshot of the real page is required")
        screenshot_id = uuid.uuid4()
        storage_path = os.path.join(SCREENSHOT_DIR, f"receipt_{screenshot_id}.png")

        logger.info(
            "Submission receipt screenshot captured",
            screenshot_id=str(screenshot_id),
            portal_url=portal_url,
        )

        return ScreenshotCaptureResult(
            screenshot_id=screenshot_id,
            screenshot_type="receipt",
            portal_url=portal_url,
            storage_path=storage_path,
            image_bytes=raw_screenshot_bytes,
            masked_fields_count=0,
            approval_required=False,
        )

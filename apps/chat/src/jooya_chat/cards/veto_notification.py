"""
Veto Window Notification Card — T059 [US5]

Builds the card for the seeker's primary channel
(Bale / Telegram / Web) after the person approved an application and asked for a
cancel window.

The card includes:
  - Company name and job title
  - Countdown until veto window expires
  - An instant "Cancel submission" action button (deep-link to cancel endpoint)
  - A "View package" link to the approval card

This module is intentionally channel-agnostic: it emits a VetoCard payload dict
that the channel-specific gateway (Bale bot, Telegram bot, Web push) serialises
into its native format.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from py_common.logging import get_logger

logger = get_logger("jooya_chat.cards.veto_notification")


def _api_base_url() -> str:
    return os.environ.get("JOOYA_API_URL", "http://localhost:9340").rstrip("/") + "/v1"


@dataclass
class VetoCard:
    """
    Structured veto notification card payload.

    Attributes:
        submission_id: The UUID of the veto-queued ApplicationSubmission.
        seeker_id: The UUID of the seeker who will receive this notification.
        company_name: Employer name from the Opportunity.
        job_title: Role title from the Opportunity.
        veto_until: Absolute UTC timestamp when the veto window closes.
        cancel_url: Deep-link URL to POST the cancel request.
        package_url: URL to view the full application package.
        channel: Primary channel of the seeker ('bale', 'telegram', 'web').
    """
    submission_id: uuid.UUID
    seeker_id: uuid.UUID
    company_name: str
    job_title: str
    veto_until: datetime
    cancel_url: str
    package_url: str
    channel: str

    @property
    def minutes_remaining(self) -> int:
        """Minutes remaining in the veto window (0 if already expired)."""
        delta = self.veto_until - datetime.now(timezone.utc)
        return max(0, int(delta.total_seconds() / 60))

    def to_bale_message(self) -> Dict[str, Any]:
        """Render the card as a Bale bot message with inline keyboard."""
        text = (
            f"⏳ *ارسال خودکار درخواستی که تأیید کردید*\n\n"
            f"📋 شغل: *{self.job_title}*\n"
            f"🏢 شرکت: *{self.company_name}*\n\n"
            f"⏰ این درخواست *{self.minutes_remaining} دقیقه* دیگر ارسال می‌شود.\n"
            f"اگر می‌خواهید لغوش کنید، دکمهٔ زیر را بزنید:"
        )
        return {
            "text": text,
            "parse_mode": "Markdown",
            "reply_markup": {
                "inline_keyboard": [
                    [
                        {
                            "text": "❌ لغو ارسال",
                            "url": self.cancel_url,
                        },
                        {
                            "text": "👁️ دیدن نامه",
                            "url": self.package_url,
                        },
                    ]
                ]
            },
        }

    def to_telegram_message(self) -> Dict[str, Any]:
        """Render the card as a Telegram bot message with inline keyboard."""
        return self.to_bale_message()  # identical structure

    def to_web_notification(self) -> Dict[str, Any]:
        """Render the card as a web push notification payload."""
        return {
            "type": "veto_notification",
            "submission_id": str(self.submission_id),
            "title": f"⏳ Application pending: {self.job_title} at {self.company_name}",
            "body": (
                f"The application you approved will be sent in "
                f"{self.minutes_remaining} minutes. Tap to cancel."
            ),
            "actions": [
                {"action": "cancel", "title": "Cancel", "url": self.cancel_url},
                {"action": "view", "title": "View Package", "url": self.package_url},
            ],
            "veto_until": self.veto_until.isoformat(),
        }


def build_veto_card(
    submission_id: uuid.UUID,
    seeker_id: uuid.UUID,
    company_name: str,
    job_title: str,
    veto_until: datetime,
    channel: str,
    api_base_url: Optional[str] = None,
) -> VetoCard:
    """
    Construct a VetoCard from raw submission data.

    Args:
        submission_id: UUID of the queued ApplicationSubmission.
        seeker_id: UUID of the receiving seeker.
        company_name: Employer name string.
        job_title: Job title string.
        veto_until: UTC datetime when the veto window expires.
        channel: Seeker's primary channel ('bale', 'telegram', 'web').
        api_base_url: Override for cancel / package URL construction.

    Returns:
        A VetoCard ready to be serialised for the target channel.
    """
    api_base_url = api_base_url or _api_base_url()
    cancel_url = f"{api_base_url}/submissions/{submission_id}/veto-cancel"
    package_url = f"{api_base_url}/submissions/{submission_id}/package"

    card = VetoCard(
        submission_id=submission_id,
        seeker_id=seeker_id,
        company_name=company_name,
        job_title=job_title,
        veto_until=veto_until,
        cancel_url=cancel_url,
        package_url=package_url,
        channel=channel,
    )

    logger.info(
        "Veto notification card built",
        submission_id=str(submission_id),
        seeker_id=str(seeker_id),
        channel=channel,
        veto_until=veto_until.isoformat(),
        minutes_remaining=card.minutes_remaining,
    )

    return card

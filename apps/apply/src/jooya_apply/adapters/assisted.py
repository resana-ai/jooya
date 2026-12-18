"""
Personal Contact Detector & Assisted Apply Adapter — T066 [US6]

Enforces FR-028:
  "System MUST convert any application requiring contact with an individual recruiter's
   personal messaging account into an 'Assisted Apply' package, strictly refusing
   automated messaging to personal accounts."

Detects personal messenger accounts (Telegram handles, mobile phone numbers, WhatsApp links)
and generates a candidate-facing Assisted Apply bundle containing pre-drafted outreach text,
and step-by-step instructions for the candidate to dispatch manually.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from py_common.logging import get_logger

logger = get_logger("jooya_apply.adapters.assisted")

# Known official corporate bot or system suffixes that are NOT personal accounts
OFFICIAL_BOT_SUFFIXES = ["bot", "applybot", "jobbot", "careersbot"]


@dataclass
class DetectedContact:
    """Individual contact extracted from job posting."""
    contact_type: str  # 'telegram', 'phone', 'email', 'url', 'whatsapp', 'bale'
    value: str
    is_personal: bool = False


@dataclass
class PersonalContactCheckResult:
    """Outcome of personal recruiter contact inspection."""
    has_personal_contact: bool
    contacts: List[DetectedContact] = field(default_factory=list)
    primary_personal_contact: Optional[str] = None
    contact_type: str = "none"
    recommended_channel: str = "resana_apply"
    refusal_reason: Optional[str] = None

    @property
    def should_route_to_assisted(self) -> bool:
        return self.has_personal_contact


class PersonalContactDetector:
    """
    Analyzes job posting contacts and determines if they require personal outreach.
    """

    @classmethod
    def analyze_contacts(cls, contacts: List[str], text: Optional[str] = None) -> PersonalContactCheckResult:
        """
        Inspect contact list and raw text for individual recruiter IDs and phone numbers.
        """
        all_contacts: List[DetectedContact] = []
        personal_contacts: List[DetectedContact] = []

        combined_items = list(contacts)
        if text:
            # Also scan raw text for handles & phones if not already present
            tg_handles = re.findall(r"(?:https?://t\.me/|(?<![\w.+-])@)([a-zA-Z0-9_]{5,32})", text)
            for h in tg_handles:
                h_str = f"@{h}"
                if h_str not in combined_items:
                    combined_items.append(h_str)

            phones = re.findall(r"(?:(?:\+98|0098|0)?9\d{9})\b", text)
            for p in phones:
                if p not in combined_items:
                    combined_items.append(p)

        for c in combined_items:
            c_clean = c.strip()
            if not c_clean:
                continue

            # 1. Telegram handles / links
            if c_clean.startswith("@") or "t.me/" in c_clean:
                raw_handle = c_clean.replace("https://t.me/", "").replace("http://t.me/", "").lstrip("@")
                is_official_bot = any(raw_handle.lower().endswith(s) for s in OFFICIAL_BOT_SUFFIXES)
                # Any non-bot Telegram handle is treated as personal recruiter messenger account
                is_personal = not is_official_bot
                dc = DetectedContact(contact_type="telegram", value=c_clean, is_personal=is_personal)
                all_contacts.append(dc)
                if is_personal:
                    personal_contacts.append(dc)

            # 2. Iranian mobile phone numbers (09... or +989...)
            elif re.search(r"(?:(?:\+98|0098|0)?9\d{9})\b", c_clean):
                dc = DetectedContact(contact_type="phone", value=c_clean, is_personal=True)
                all_contacts.append(dc)
                personal_contacts.append(dc)

            # 3. WhatsApp links
            elif "wa.me/" in c_clean or "whatsapp.com" in c_clean:
                dc = DetectedContact(contact_type="whatsapp", value=c_clean, is_personal=True)
                all_contacts.append(dc)
                personal_contacts.append(dc)

            # 4. Email addresses
            elif "@" in c_clean and "." in c_clean:
                dc = DetectedContact(contact_type="email", value=c_clean, is_personal=False)
                all_contacts.append(dc)

            # 5. URLs / Web career portals
            elif c_clean.startswith("http"):
                dc = DetectedContact(contact_type="url", value=c_clean, is_personal=False)
                all_contacts.append(dc)

        has_personal = len(personal_contacts) > 0
        primary_contact = personal_contacts[0].value if personal_contacts else None
        contact_type = personal_contacts[0].contact_type if personal_contacts else "none"

        refusal_reason = None
        if has_personal:
            refusal_reason = (
                f"راه تماس این آگهی حساب شخصی یک نفر است ({primary_contact}). جویا به حساب شخصی کسی پیام نمی‌دهد؛ "
                "نامه را آماده می‌کند و خودتان می‌فرستید."
            )

        recommended_channel = "assisted" if has_personal else ("email" if any(c.contact_type == "email" for c in all_contacts) else "resana_apply")

        return PersonalContactCheckResult(
            has_personal_contact=has_personal,
            contacts=all_contacts,
            primary_personal_contact=primary_contact,
            contact_type=contact_type,
            recommended_channel=recommended_channel,
            refusal_reason=refusal_reason,
        )


@dataclass
class AssistedApplyPackage:
    """Pre-assembled package given to the candidate to apply manually."""
    title: str
    company_name: str
    contact_target: str
    contact_type: str
    resume_asset_id: Optional[str]  # None: Jooya made no file, the person attaches their own résumé
    intro_message_fa: str
    intro_message_en: str
    instructions_fa: List[str]
    instructions_en: List[str]
    automated_dispatch_blocked: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "company_name": self.company_name,
            "contact_target": self.contact_target,
            "contact_type": self.contact_type,
            "resume_asset_id": self.resume_asset_id,
            "intro_message_fa": self.intro_message_fa,
            "intro_message_en": self.intro_message_en,
            "instructions_fa": self.instructions_fa,
            "instructions_en": self.instructions_en,
            "automated_dispatch_blocked": self.automated_dispatch_blocked,
            "created_at": self.created_at.isoformat(),
        }


class AssistedApplyAdapter:
    """
    Assembles Assisted Apply packages and safely intercepts submission dispatch.
    """

    @classmethod
    def assemble_package(
        cls,
        title: str,
        company_name: str,
        contact_target: str,
        contact_type: str,
        resume_asset_id: Optional[str] = None,
    ) -> AssistedApplyPackage:
        """Create structured manual application kit."""
        intro_fa = (
            f"سلام و وقت بخیر،\n"
            f"آگهی استخدام «{title}» در «{company_name}» را دیدم و رزومه‌ام را برایتان می‌فرستم.\n"
            f"خوشحال می‌شوم اگر مناسب بود، زمانی برای مصاحبه و آشنایی بیشتر هماهنگ کنیم.\n\n"
            f"با تشکر و احترام"
        )

        intro_en = (
            f"Hello and good day,\n\n"
            f"Regarding the '{title}' position at '{company_name}', please find my résumé attached for your consideration.\n"
            f"I would welcome the opportunity to discuss how my qualifications align with your requirements.\n\n"
            f"Best regards"
        )

        instructions_fa = [
            f"۱. فایل رزومهٔ آماده‌شده ({resume_asset_id}) را دانلود کنید."
            if resume_asset_id
            else "۱. فایل رزومهٔ خودتان را آماده کنید.",
            "۲. متن پیام را کپی کنید.",
            f"۳. آن را خودتان به {contact_target} بفرستید.",
            "جویا به حساب شخصی کسی پیام نمی‌دهد.",
        ]

        instructions_en = [
            f"1. Download your prepared résumé file ({resume_asset_id})."
            if resume_asset_id
            else "1. Have your own résumé file ready.",
            "2. Copy the drafted introduction message above.",
            f"3. Send it directly in your messenger app to {contact_target}.",
            "Jooya does not message personal accounts.",
        ]

        logger.info(
            "Assisted Apply package assembled",
            title=title,
            company=company_name,
            contact=contact_target,
            contact_type=contact_type,
        )

        return AssistedApplyPackage(
            title=title,
            company_name=company_name,
            contact_target=contact_target,
            contact_type=contact_type,
            resume_asset_id=resume_asset_id,
            intro_message_fa=intro_fa,
            intro_message_en=intro_en,
            instructions_fa=instructions_fa,
            instructions_en=instructions_en,
            automated_dispatch_blocked=True,
        )

"""
Forwarded Opportunity Evaluation Card — T064/T066 [US6]

Formats the evaluated forwarded post or external URL into interactive cards
for Telegram, Bale, and Web chat.
Displays:
  - Extracted Job Title & Company Name
  - Match Score with visual badge
  - Strengths quotes (exactly 2) & Constructive gap (exactly 1)
  - Contact method & Assisted Apply notice when personal contacts are detected
  - Single-click action buttons: Prepare / Save / Dismiss
"""

from __future__ import annotations

from typing import Any, Dict


def generate_forwarded_evaluation_card(
    data: Dict[str, Any],
    locale: str = "fa",
) -> Dict[str, Any]:
    """
    Generate structured opportunity evaluation card schema for chat and web.
    """
    is_fa = locale == "fa"

    title = data.get("title", "شغل بدون عنوان")
    company = data.get("company_name", "کارفرمای نامشخص")
    match_score = data.get("match_score", 0)
    strengths = data.get("strengths", [])
    gaps = data.get("gaps", [])
    requirements = data.get("requirements", [])
    has_personal = data.get("has_personal_contact", False)
    recommended_channel = data.get("recommended_channel", "resana_apply")
    refusal_reason = data.get("refusal_reason")
    opportunity_id = data.get("opportunity_id")

    channel_display_fa = {
        "assisted": "خودتان می‌فرستید",
        "email": "ارسال با ایمیل",
        "resana_apply": "جویا از طریق رسانا می‌فرستد",
    }.get(recommended_channel, recommended_channel)

    channel_display_en = {
        "assisted": "Assisted Apply",
        "email": "Direct Email",
        "resana_apply": "Resana Network Apply",
    }.get(recommended_channel, recommended_channel)

    sections = [
        {
            "id": "overview",
            "label": "مشخصات شغل" if is_fa else "The job",
            "title": title,
            "company": company,
            "match_score": match_score,
            "city": data.get("city"),
            "remote_type": data.get("remote_type", "any"),
        },
        {
            "id": "rationale",
            "label": "چقدر به شما می‌خورد" if is_fa else "How well it fits you",
            "strengths": strengths,
            "gaps": gaps,
        },
        {
            "id": "requirements",
            "label": "مهارت‌های لازم" if is_fa else "Required skills",
            "items": requirements,
        },
    ]

    if has_personal:
        sections.append({
            "id": "safety_notice",
            "label": "روش ارسال" if is_fa else "How it is sent",
            "type": "assisted_apply_notice",
            "notice": refusal_reason or (
                "راه تماس این آگهی حساب شخصی یک نفر است؛ جویا به حساب شخصی کسی پیام نمی‌دهد و خودتان می‌فرستید."
                if is_fa else "The contact is someone's personal account. Jooya does not message personal accounts, so you send it yourself."
            ),
            "channel": channel_display_fa if is_fa else channel_display_en,
        })

    actions = [
        {
            "id": "prepare",
            "label": "آماده کردن نامه" if is_fa else "Prepare Letter",
            "action_type": "prepare_opportunity",
            "opportunity_id": str(opportunity_id) if opportunity_id else None,
            "style": "primary",
        },
        {
            "id": "save",
            "label": "ذخیره" if is_fa else "Save Opportunity",
            "action_type": "save_opportunity",
            "opportunity_id": str(opportunity_id) if opportunity_id else None,
            "style": "secondary",
        },
        {
            "id": "dismiss",
            "label": "نمی‌خواهم" if is_fa else "Not interested",
            "action_type": "dismiss_opportunity",
            "opportunity_id": str(opportunity_id) if opportunity_id else None,
            "style": "danger",
        },
    ]

    return {
        "card_type": "forwarded_opportunity_evaluation",
        "version": "1.0",
        "title": f"بررسی آگهی: {title}" if is_fa else f"About this posting: {title}",
        "company": company,
        "match_score": match_score,
        "sections": sections,
        "actions": actions,
    }


def format_forwarded_evaluation_message(
    data: Dict[str, Any],
    locale: str = "fa",
) -> str:
    """Format evaluation results as a formatted markdown text message."""
    is_fa = locale == "fa"
    title = data.get("title", "")
    company = data.get("company_name", "")
    score = data.get("match_score", 0)
    strengths = data.get("strengths", [])
    gaps = data.get("gaps", [])
    has_personal = data.get("has_personal_contact", False)
    primary_contact = data.get("primary_contact")

    if is_fa:
        lines = [
            "این آگهی را بررسی کردم.",
            f"عنوان: {title}",
            f"کارفرما: {company}",
            f"تطابق با شما: {score}٪",
            "",
            "دلیل‌ها:",
        ]
        for s in strengths:
            lines.append(f"- {s}")

        if gaps:
            lines.append("")
            lines.append("چیزهایی که کم دارید:")
            for g in gaps:
                lines.append(f"- {g}")

        if has_personal:
            lines.append("")
            lines.append(f"راه تماس آن حساب شخصی یک نفر است ({primary_contact or ''}).")
            lines.append("جویا به حساب شخصی کسی پیام نمی‌دهد؛ نامه را آماده می‌کند و خودتان می‌فرستید.")

        lines.append("")
        lines.append("برای نوشتن نامه، دکمهٔ «آماده کردن نامه» را بزنید. بدون تأیید شما چیزی فرستاده نمی‌شود.")
    else:
        lines = [
            "I scored this posting.",
            f"Title: {title}",
            f"Employer: {company}",
            f"Match: {score}%",
            "",
            "Why:",
        ]
        for s in strengths:
            lines.append(f"- {s}")

        if gaps:
            lines.append("")
            lines.append("Missing:")
            for g in gaps:
                lines.append(f"- {g}")

        if has_personal:
            lines.append("")
            lines.append(f"Its contact is someone's personal account ({primary_contact or ''}).")
            lines.append("Jooya does not message personal accounts: it prepares the letter and you send it.")

    return "\n".join(lines)

from typing import Any, Dict


def format_persian_number(num: int) -> str:
    """Format an integer with commas and Persian glyphs."""
    formatted = f"{num:,}"
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    english_digits = "0123456789"
    trans = str.maketrans("".join(english_digits), "".join(persian_digits))
    return formatted.translate(trans)


def generate_onboarding_summary_card(
    state: Dict[str, Any],
    locale: str = "fa",
) -> Dict[str, Any]:
    """
    Generate the 'What you told me' confirmation card schema
    for chat channels (Bale, Telegram, Web).
    """
    is_fa = locale == "fa"

    roles = state.get("target_roles", [])
    skills = state.get("skills", [])
    cities = state.get("cities", [])
    remote_pref = state.get("remote_preference", "any")

    remote_labels = {
        "remote_only": "دورکاری کامل" if is_fa else "Full Remote",
        "hybrid": "ترکیبی" if is_fa else "Hybrid",
        "on_site": "حضوری" if is_fa else "On-Site",
        "any": "فرقی ندارد" if is_fa else "Any",
    }
    remote_label = remote_labels.get(remote_pref, remote_labels["any"])

    min_sal = state.get("min_salary")
    if min_sal:
        tomans = min_sal // 10
        sal_display = (
            f"{format_persian_number(tomans)} تومان در ماه"
            if is_fa
            else f"{tomans:,} Tomans/mo"
        )
    else:
        sal_display = "توافقی" if is_fa else "Negotiable"

    blocked = state.get("blocked_employers", [])
    autonomy = state.get("autonomy_level", "act_with_approval")
    autonomy_display = (
        "نامه فقط با درخواست شما"
        if autonomy == "act_with_approval"
        else "نامه خودکار آماده می‌شود، ولی فقط با تأیید شما فرستاده می‌شود"
    ) if is_fa else (
        "Letters only when you ask"
        if autonomy == "act_with_approval"
        else "Prepares by itself; sends only with your approval"
    )

    daily_cap = state.get("daily_cap", 3)
    channel = state.get("primary_channel", "web")

    card = {
        "card_type": "onboarding_summary",
        "version": "1.0",
        "title": "آنچه گفتید" if is_fa else "What you told me",
        "subtitle": "اگر درست است، تأیید کنید."
        if is_fa
        else "Confirm it if it is right.",
        "sections": [
            {
                "id": "criteria",
                "label": "کار دلخواه من" if is_fa else "What I look for",
                "fields": {
                    "roles": roles,
                    "skills": skills,
                    "locations": cities,
                    "remote_mode": remote_label,
                    "minimum_salary": sal_display,
                },
            },
            {
                "id": "confidentiality",
                "label": "کارفرماهای مسدود" if is_fa else "Blocked employers",
                "blocked_count": len(blocked),
                "companies": blocked,
                "note": "جویا برای هیچ‌کدام از این شرکت‌ها درخواستی آماده نمی‌کند و نمی‌فرستد."
                if is_fa
                else "Jooya never prepares or sends an application to these employers.",
            },
            {
                "id": "autonomy_and_caps",
                "label": "جویا چه کارهایی بکند" if is_fa else "What Jooya may do",
                "autonomy_level": autonomy,
                "autonomy_label": autonomy_display,
                "daily_cap": daily_cap,
                "channel": channel,
            },
        ],
        "actions": [
            {
                "id": "confirm_and_activate",
                "label": "تأیید و شروع"
                if is_fa
                else "Confirm and start",
                "action_type": "activate_seeker",
                "style": "primary",
            },
            {
                "id": "edit_criteria",
                "label": "تغییر دادن" if is_fa else "Change",
                "action_type": "edit_criteria",
                "style": "secondary",
            },
            {
                "id": "add_blocked",
                "label": "+ مسدود کردن شرکت" if is_fa else "+ Add Blocked Company",
                "action_type": "add_blocked_employer",
                "style": "secondary",
            },
        ],
    }

    return card

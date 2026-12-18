import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

QUESTIONS: List[Dict[str, Any]] = [
    {
        "step": 1,
        "key": "target_roles",
        "question_fa": "سلام، من جویا هستم و برایتان دنبال شغل می‌گردم.\nچه عنوان شغلی‌ای می‌خواهید؟ (مثلاً: توسعه‌دهندهٔ پایتون)",
        "question_en": "Hello, I am Jooya and I look for jobs for you.\nWhich job title do you want? (for example: Python developer)",
    },
    {
        "step": 2,
        "key": "skills",
        "question_fa": "چه مهارت‌هایی دارید؟ (با ویرگول جدا کنید)",
        "question_en": "What are your primary skills and technologies? (comma separated)",
    },
    {
        "step": 3,
        "key": "cities_remote",
        "question_fa": "در کدام شهرها می‌خواهید کار کنید و چطور؟ (حضوری، دورکاری یا ترکیبی)",
        "question_en": "Which cities are you interested in, and what is your remote preference? (on_site, remote, hybrid)",
    },
    {
        "step": 4,
        "key": "min_salary",
        "question_fa": "حداقل حقوق ماهانه‌ای که قبول می‌کنید چقدر است؟ (با واحد؛ مثلاً ۵۰ میلیون تومان. اگر مهم نیست، بنویسید «مهم نیست».)",
        "question_en": "What is the lowest monthly pay you accept? (with its unit, for example 50 million tomans; write 'any' if it does not matter)",
    },
    {
        "step": 5,
        "key": "blocked_employers",
        "question_fa": "برای کدام کارفرماها هیچ‌وقت نباید درخواست بفرستم؟ (نام یا آدرس سایت؛ اگر ندارید، بنویسید «هیچ‌کدام».)",
        "question_en": "Which employers must never get an application from you? (names or domains; write 'none' if there are none)",
    },
    {
        "step": 6,
        "key": "is_current_employer",
        "question_fa": "کارفرمای فعلی شما هم در این فهرست هست؟ (بله یا خیر)",
        "question_en": "Is your current employer on this list? (yes or no)",
    },
    {
        "step": 7,
        "key": "autonomy_level",
        "question_fa": "جویا کی نامه بنویسد؟\n۱. فقط وقتی شما بخواهید\n۲. برای فرصت‌های خیلی مناسب، خودش بنویسد\nدر هر دو حالت، بدون تأیید شما چیزی فرستاده نمی‌شود.",
        "question_en": "When should Jooya prepare letters?\n1. Only when you ask\n2. By itself, for very good matches\nEither way, nothing is sent without your approval.",
    },
    {
        "step": 8,
        "key": "daily_cap_and_channel",
        "question_fa": "هر روز حداکثر چند درخواست فرستاده شود؟ (عددی از ۱ تا ۱۰)",
        "question_en": "At most how many applications a day? (a number from 1 to 10)",
    },
]

RESUME_EXPIRY_DAYS = 7
NOBODY = {
    "هیچ", "هیچکدام", "هیچ کدام", "هیچ‌کدام", "هیچ شرکتی", "ندارم", "ندارد", "نه", "خیر", "none", "no",
    "nobody", "no one",
}


def parse_amount_irr(text: str) -> Optional[int]:
    """A monthly amount in rials, or ``None`` when no unit is given: 50 million could be either."""
    lowered = text.lower()
    toman = any(w in lowered for w in ("تومان", "تومن", "toman"))
    rial = any(w in lowered for w in ("ریال", "rial", "irr"))
    found = re.search(r"\d+(?:[.,،٬٫/]\d+)*", lowered)
    if toman == rial or found is None:
        return None
    number = found.group(0)
    if any(w in lowered for w in ("میلیون", "ملیون", "million")):
        whole = re.sub(r"[.,،٬٫/]", ".", number)
        if whole.count(".") > 1:
            return None
        amount = Decimal(whole) * 1_000_000
    else:
        amount = Decimal(re.sub(r"[.,،٬٫/]", "", number))
    irr = int(amount * (10 if toman else 1))
    return irr if irr <= 10**15 else None


class IntakeDialogEngine:
    """State machine governing the 8-question conversational onboarding."""

    def __init__(self, resume_days: int = RESUME_EXPIRY_DAYS):
        self.resume_days = resume_days

    def should_resume(
        self,
        last_interaction_at: Optional[datetime],
        current_step: int,
    ) -> bool:
        """Verify if intake can resume or if it expired after 7 days."""
        if not last_interaction_at or current_step <= 0 or current_step > len(QUESTIONS):
            return False
        
        # Ensure timezone-aware comparison
        now = datetime.now(timezone.utc)
        if last_interaction_at.tzinfo is None:
            last_interaction_at = last_interaction_at.replace(tzinfo=timezone.utc)

        return (now - last_interaction_at) <= timedelta(days=self.resume_days)

    def get_question(self, step: int, locale: str = "fa") -> Optional[str]:
        """Fetch question text by 1-based step index."""
        if 1 <= step <= len(QUESTIONS):
            q = QUESTIONS[step - 1]
            return str(q["question_fa"] if locale == "fa" else q["question_en"])
        return None

    def process_turn(
        self,
        current_step: int,
        user_input: str,
        current_state: Dict[str, Any],
        locale: str = "fa",
    ) -> Tuple[int, Dict[str, Any], str, bool]:
        """
        Process user response for the current step, update state, and return:
        (next_step, updated_state, next_prompt, is_complete)
        """
        updated_state = dict(current_state)

        if current_step < 1:
            # Starting new dialog
            next_step = 1
            return next_step, updated_state, self.get_question(1, locale) or "", False

        # Extract answer according to step
        q_idx = current_step - 1
        if q_idx < len(QUESTIONS):
            key = QUESTIONS[q_idx]["key"]
            unclear = self._parse_and_store(key, user_input, updated_state)
            if unclear:  # ask the same question again rather than guess
                return current_step, updated_state, unclear[0 if locale == "fa" else 1], False

        next_step = current_step + 1
        if next_step > len(QUESTIONS):
            # All 8 questions answered
            completion_msg = (
                "همه را نوشتم. خلاصه را ببینید و اگر درست است، تأیید کنید."
                if locale == "fa"
                else "That is everything. Read the summary and confirm it if it is right."
            )
            return next_step, updated_state, completion_msg, True

        next_prompt = self.get_question(next_step, locale) or ""
        return next_step, updated_state, next_prompt, False

    def _parse_and_store(
        self, key: str, text: str, state: Dict[str, Any]
    ) -> Optional[Tuple[str, str]]:
        """Parse structured fields from free text input. Returns a question (fa, en) when the answer
        cannot be understood; a guess here would decide where applications go."""
        cleaned = text.strip()

        if key == "target_roles":
            roles = [r.strip() for r in re.split(r"[,،؛;\n]+", cleaned) if r.strip()]
            if not roles or len(roles) > 10 or any(len(r) > 120 for r in roles):
                return (
                    "لطفاً یک تا ده عنوان شغلی کوتاه بنویسید و با ویرگول جدا کنید.",
                    "Please give one to ten short job titles, separated by commas.",
                )
            state["target_roles"] = roles

        elif key == "skills":
            skills = [s.strip() for s in re.split(r"[,،؛;\n]+", cleaned) if s.strip()]
            state["skills"] = [s[:120] for s in skills[:50]]

        elif key == "cities_remote":
            remote = "any"
            if any(w in cleaned.lower() for w in ["دورکار", "دورکاری", "remote"]):
                remote = "remote_only"
            elif any(w in cleaned.lower() for w in ["هیبرید", "ترکیبی", "hybrid"]):
                remote = "hybrid"
            elif any(w in cleaned.lower() for w in ["حضوری", "on-site", "onsite"]):
                remote = "on_site"

            cities = []
            for city in ["تهران", "اصفهان", "مشهد", "شیراز", "تبریز", "کرج", "یزد", "رشت"]:
                if city in cleaned:
                    cities.append(city)
            state["cities"] = cities
            state["remote_preference"] = remote

        elif key == "min_salary":
            state["min_salary"], state["salary_currency"] = None, "IRR"
            if re.search(r"\d", cleaned):
                amount = parse_amount_irr(cleaned)
                if amount is None:
                    return (
                        "لطفاً مبلغ را با واحد بنویسید؛ مثلاً «۵۰ میلیون تومان» یا «۵۰۰٬۰۰۰٬۰۰۰ ریال».",
                        "Please write the amount with its unit, e.g. '50 million tomans' or '500,000,000 rials'.",
                    )
                state["min_salary"] = amount

        elif key == "blocked_employers":
            if re.sub(r"[\s.!،,]+", " ", cleaned.lower()).strip() in NOBODY:
                state["blocked_employers"] = []
            else:
                items = [b.strip() for b in re.split(r"[,،؛;\n]+", cleaned) if b.strip()]
                state["blocked_employers"] = [b[:255] for b in items[:100]]

        elif key == "is_current_employer":
            is_curr = any(w in cleaned.lower() for w in ["بله", "آره", "yes", "true"])
            state["is_current_employer"] = is_curr

        elif key == "autonomy_level":
            if any(w in cleaned for w in ["۲", "2", "خودکار", "autonomous"]):
                state["autonomy_level"] = "autonomous_within_limits"
            else:
                state["autonomy_level"] = "act_with_approval"

        elif key == "daily_cap_and_channel":
            # Daily cap digits
            caps = re.findall(r"\d+", cleaned)
            cap = int(caps[0]) if caps else 3
            if not 1 <= cap <= 10:
                return (
                    "سقف روزانه باید عددی از ۱ تا ۱۰ باشد. لطفاً دوباره بنویسید.",
                    "The daily cap must be a number from 1 to 10. Please try again.",
                )
            state["daily_cap"] = cap

            channel = "web"
            if any(w in cleaned.lower() for w in ["تلگرام", "telegram"]):
                channel = "telegram"
            elif re.search(r"(?<!\w)(بله|bale)(?!\w)", cleaned.lower()):
                channel = "bale"
            state["primary_channel"] = channel
        return None

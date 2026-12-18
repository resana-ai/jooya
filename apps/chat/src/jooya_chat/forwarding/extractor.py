"""
Telegram and Bale Forwarded Post Extractor — T064 [US6]

Extracts structured job posting information from forwarded messages on Telegram and Bale.
Performs resilient heuristic and regex-based extraction of:
  - Role / Job Title
  - Employer / Company Name
  - Tech Skills & Requirements
  - Contact channels (Email, Telegram handles, Phone numbers, URLs)
  - Location & Remote preferences
  - Forwarded channel origin and message ID

Enforces FR-027: Evaluate forwarded Telegram channel posts within 15 seconds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set

from jooya_api.models.blocked_employer import UNKNOWN_EMPLOYER
from py_common.logging import get_logger

logger = get_logger("jooya_chat.forwarding.extractor")

# Common technology keywords to recognize in Persian and English postings
KNOWN_TECH_KEYWORDS = [
    "Python", "FastAPI", "Django", "Flask", "PostgreSQL", "MySQL", "Redis",
    "Kafka", "Docker", "Kubernetes", "React", "Next.js", "Vue", "Angular",
    "TypeScript", "JavaScript", "Node.js", "Go", "Golang", "Java", "Spring",
    "C#", ".NET", "Rust", "GraphQL", "gRPC", "Git", "CI/CD", "Linux",
    "Microservices", "RabbitMQ", "Celery", "MongoDB", "Elasticsearch",
    "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow", "Pandas",
    "NumPy", "AWS", "Terraform", "Prometheus", "Grafana",
]

# Cities in Iran
IRANIAN_CITIES = [
    "تهران", "مشهد", "اصفهان", "شیراز", "تبریز", "کرج", "قم", "اهواز",
    "کرمانشاه", "رشت", "کرمان", "ارومیه", "یزد", "همدان", "زاهدان", "قزوین",
]


PERSIAN_TECH_MAP = {
    "پایتون": "Python",
    "جنگو": "Django",
    "فست‌ای‌پی‌آی": "FastAPI",
    "داکر": "Docker",
    "کوبرنتیز": "Kubernetes",
    "پستگرس": "PostgreSQL",
    "پستگرس‌کیوال": "PostgreSQL",
    "ردیس": "Redis",
    "کافکا": "Kafka",
    "ریکت": "React",
    "نکست": "Next.js",
    "نودجی‌اس": "Node.js",
    "تایپ‌اسکریپت": "TypeScript",
    "جاوااسکریپت": "JavaScript",
    "میکروسرویس": "Microservices",
    "گولنگ": "Go",
    "جاوا": "Java",
}


@dataclass
class ForwardedMessageInfo:
    """Metadata about a forwarded message from Telegram or Bale."""
    text: str
    channel_source: Optional[str] = None
    channel_title: Optional[str] = None
    message_id: Optional[str] = None
    platform: str = "telegram"
    is_forwarded: bool = False
    forward_date: Optional[datetime] = None
    raw_payload: Dict[str, Any] = field(default_factory=dict)



@dataclass
class ParsedJobPosting:
    """Standardized representation of an extracted job posting."""
    title: str
    company_name: str
    requirements: List[str] = field(default_factory=list)
    contacts: List[str] = field(default_factory=list)
    salary_amount: Optional[int] = None
    salary_currency: str = "IRR"
    city: Optional[str] = None
    remote_type: str = "any"
    raw_text: str = ""
    source: str = "telegram_forward"
    channel_source: Optional[str] = None
    message_id: Optional[str] = None
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "company_name": self.company_name,
            "requirements": self.requirements,
            "contacts": self.contacts,
            "salary_amount": self.salary_amount,
            "salary_currency": self.salary_currency,
            "city": self.city,
            "remote_type": self.remote_type,
            "raw_text": self.raw_text,
            "source": self.source,
            "channel_source": self.channel_source,
            "message_id": self.message_id,
            "description": self.description,
        }


class ForwardedPostExtractor:
    """
    Parses forwarded Telegram and Bale messages to extract job postings.
    """

    @classmethod
    def extract_from_telegram_payload(cls, payload: Dict[str, Any]) -> ForwardedMessageInfo:
        """
        Extract forwarded message details from Telegram Bot API webhook structure.
        Handles both Telegram Bot API <= 6.x and 7.0+ (forward_origin).
        """
        message = payload.get("message") or payload
        text = message.get("text") or message.get("caption") or ""
        msg_id = str(message.get("message_id", ""))

        channel_source = None
        channel_title = None
        forward_msg_id = None
        forward_date = None
        is_forwarded = False

        # Telegram Bot API 7.0+ (forward_origin)
        if "forward_origin" in message:
            is_forwarded = True
            origin = message["forward_origin"]
            origin_type = origin.get("type", "")
            if origin_type == "channel":
                chat = origin.get("chat", {})
                channel_title = chat.get("title")
                channel_source = f"@{chat['username']}" if chat.get("username") else str(chat.get("id", ""))
                forward_msg_id = str(origin.get("message_id", ""))
            elif origin_type == "user":
                sender_user = origin.get("sender_user", {})
                channel_source = f"@{sender_user['username']}" if sender_user.get("username") else sender_user.get("first_name")
            elif origin_type == "chat":
                chat = origin.get("sender_chat", {})
                channel_title = chat.get("title")
                channel_source = f"@{chat['username']}" if chat.get("username") else str(chat.get("id", ""))

            date_val = origin.get("date")
            if date_val:
                forward_date = datetime.fromtimestamp(date_val, tz=timezone.utc)

        # Telegram Bot API <= 6.x legacy fields
        elif "forward_from_chat" in message:
            is_forwarded = True
            chat = message["forward_from_chat"]
            channel_title = chat.get("title")
            channel_source = f"@{chat['username']}" if chat.get("username") else str(chat.get("id", ""))
            forward_msg_id = str(message.get("forward_from_message_id", ""))
            date_val = message.get("forward_date")
            if date_val:
                forward_date = datetime.fromtimestamp(date_val, tz=timezone.utc)

        elif "forward_from" in message:
            is_forwarded = True
            user = message["forward_from"]
            channel_source = f"@{user['username']}" if user.get("username") else user.get("first_name")

        return ForwardedMessageInfo(
            text=text.strip(),
            channel_source=channel_source,
            channel_title=channel_title,
            message_id=forward_msg_id or msg_id or None,
            platform="telegram",
            is_forwarded=is_forwarded,
            forward_date=forward_date,
            raw_payload=payload,
        )

    @classmethod
    def extract_from_bale_payload(cls, payload: Dict[str, Any]) -> ForwardedMessageInfo:
        """Extract forwarded message details from Bale webhook structure."""
        message = payload.get("message") or payload
        text = message.get("text") or message.get("caption") or ""
        msg_id = str(message.get("message_id", ""))

        channel_source = None
        channel_title = None
        is_forwarded = False

        if "forward_from_chat" in message or "forward_from" in message or "source_chat" in message:
            is_forwarded = True
            chat = message.get("forward_from_chat") or message.get("source_chat") or {}
            channel_title = chat.get("title")
            channel_source = f"@{chat['username']}" if chat.get("username") else str(chat.get("id", ""))

        return ForwardedMessageInfo(
            text=text.strip(),
            channel_source=channel_source,
            channel_title=channel_title,
            message_id=msg_id or None,
            platform="bale",
            is_forwarded=is_forwarded,
            raw_payload=payload,
        )

    @classmethod
    def parse_job_text(
        cls,
        text: str,
        source_info: Optional[ForwardedMessageInfo] = None,
    ) -> ParsedJobPosting:
        """
        Parses raw text of a job posting to extract title, company, requirements,
        contacts, city, remote preference, and salary.
        """
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        title = cls._extract_title(lines)
        company = cls._extract_company(lines)
        requirements = cls._extract_requirements(text, lines)
        contacts = cls._extract_contacts(text)
        city = cls._extract_city(text)
        remote_type = cls._extract_remote_type(text)
        salary_amount = cls._extract_salary(text)

        source = "telegram_forward"
        channel_source = None
        message_id = None

        if source_info:
            source = f"{source_info.platform}_forward"
            channel_source = source_info.channel_source or source_info.channel_title
            message_id = source_info.message_id

        return ParsedJobPosting(
            title=title,
            company_name=company,
            requirements=requirements,
            contacts=contacts,
            salary_amount=salary_amount,
            salary_currency="IRR",
            city=city,
            remote_type=remote_type,
            raw_text=text,
            source=source,
            channel_source=channel_source,
            message_id=message_id,
            description=text,
        )

    @classmethod
    def _extract_title(cls, lines: List[str]) -> str:
        """Extract job title from lines."""
        if not lines:
            return "شغل بدون عنوان"

        # Look for explicit title prefixes
        title_patterns = [
            r"^[\W_]*(?:عنوان\s*(?:شغلی)?|موقعیت\s*(?:شغلی)?|سمت|شغل|Job\s*Title|Position|Role)\s*[:：\-]\s*(.+)$",
            r"^[\W_]*(?:استخدام\s*فوری|استخدام|نیازمند|دعوت\s*به\s*همکاری|Hiring|We\s*are\s*hiring)\s*[:：\-]?\s*(.+)$",
        ]
        for line in lines[:8]:
            for pat in title_patterns:
                m = re.match(pat, line, re.IGNORECASE)
                if m:
                    extracted = m.group(1).strip()
                    # Strip any trailing punctuation
                    extracted = re.sub(r"^[«\"']|[»\"']$", "", extracted).strip()
                    if extracted and len(extracted) > 2:
                        return extracted

        # Heuristic: check if first line looks like a job title
        first_line = lines[0]
        role_indicators = [
            "مهندس", "برنامه‌نویس", "توسعه‌دهنده", "مدیر", "طراح", "کارشناس",
            "developer", "engineer", "designer", "lead", "senior", "junior", "specialist",
        ]
        if any(ind in first_line.lower() for ind in role_indicators):
            return re.sub(r"^[\W_]*[«\"']|[»\"']$", "", first_line).strip()

        # Fallback to the first non-empty line
        clean_first = re.sub(r"^[\W_]*[«\"']|[»\"']$", "", first_line).strip()
        return clean_first if len(clean_first) < 80 else clean_first[:77].rstrip() + "…"

    @classmethod
    def _extract_company(cls, lines: List[str]) -> str:
        """Extract company name."""
        company_patterns = [
            r"^[\W_]*(?:شرکت|مجموعه|سازمان|استارتاپ|کمپانی|Company|Organization)\s*[:：\-]\s*(.+)$",
            r"^[\W_]*در\s+(?:شرکت|مجموعه)\s+(.+)$",
        ]
        for line in lines[:8]:
            for pat in company_patterns:
                m = re.match(pat, line, re.IGNORECASE)
                if m:
                    extracted = m.group(1).strip()
                    extracted = re.sub(r"^[«\"']|[»\"']$", "", extracted).strip()
                    if extracted:
                        return extracted

        # A channel or a mail domain in the text is not the employer: say it is not known.
        return UNKNOWN_EMPLOYER

    @classmethod
    def _extract_requirements(cls, text: str, lines: List[str]) -> List[str]:
        """Extract requirements and tech stack."""
        found_reqs: Set[str] = set()

        # 1. Scan for known tech keywords across text (Latin)
        for kw in KNOWN_TECH_KEYWORDS:
            pattern = r"(?<![A-Za-z0-9_])" + re.escape(kw) + r"(?![A-Za-z0-9_])"
            if re.search(pattern, text, re.IGNORECASE):
                found_reqs.add(kw)

        # 1.1 Scan for Persian tech keywords
        for p_kw, en_kw in PERSIAN_TECH_MAP.items():
            if p_kw in text:
                found_reqs.add(en_kw)


        # Read only the list under an actual heading. Benefit bullets, work
        # arrangements and contact lines are not gaps in the applicant's skills.
        heading = re.compile(
            r"^(?:(?:required|technical)\s+)?(?:requirements|skills|qualifications|tech stack|"
            r"(?:مهارت|تخصص|نیازمندی)(?:[‌ ]?ها(?:ی)?)?(?:[‌ ](?:مورد نیاز|لازم))?|الزامات|شرایط)"
            r"\s*(?:[:：]\s*(.*))?$", re.IGNORECASE
        )
        stop = re.compile(
            r"^(?:benefits?|perks?|contacts?|apply|how to apply|pay|salary|location|work location|"
            r"work(?:ing)? hours|hours|contract|employment type|remote|hybrid|on[ -]?site|"
            r"(?:full|part)[ -]?time|نوع همکاری|موقعیت|محل کار|ساعت(?:‌های)? کار|ساعات کار|تماس|ارسال|حقوق|"
            r"مزایا(?:ی)?|دورکار(?:ی)?|هیبرید|حضوری|(?:تمام|پاره)[‌ ]?وقت)(?!\w)", re.IGNORECASE
        )
        bullet = re.compile(r"^(?:[-*•✓+]+|\d+[.)])\s*")
        known = {v.casefold() for v in found_reqs}
        in_list = False
        for line in lines:
            cleaned = bullet.sub("", line).strip()
            match = heading.fullmatch(cleaned)
            if match:
                in_list = True
                pieces = re.split("[,،;؛]", match.group(1) or "")
            elif not in_list:
                continue
            elif stop.match(cleaned) or cleaned.endswith((":", "：")) or cls._extract_contacts(cleaned):
                in_list = False
                continue
            else:
                pieces = [cleaned]
            for piece in pieces:
                skill = piece.strip().rstrip(".")
                if not skill or len(skill) >= 60 or stop.match(skill) or cls._extract_contacts(skill):
                    continue
                if skill in PERSIAN_TECH_MAP or skill.casefold() in known:
                    continue
                known.add(skill.casefold())
                found_reqs.add(skill)

        return sorted(found_reqs)

    @classmethod
    def _extract_contacts(cls, text: str) -> List[str]:
        """Extract contact handles, emails, phones, and urls."""
        contacts: List[str] = []

        # Emails
        emails = re.findall(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", text)
        contacts.extend(emails)

        # Telegram handles / links
        tg_handles = re.findall(r"(?:https?://t\.me/|(?<![\w.+-])@)([a-zA-Z0-9_]{5,32})", text)
        for h in tg_handles:
            # Avoid generic channel handles if they contain words like "channel"
            contact_str = f"@{h}"
            if contact_str not in contacts:
                contacts.append(contact_str)

        # Phone numbers (Iranian mobile numbers)
        phones = re.findall(r"(?:(?:\+98|0098|0)?9\d{9})\b", text)
        contacts.extend(phones)

        # External URLs (excluding standard t.me links)
        urls = re.findall(r"https?://(?!t\.me/)[^\s]+", text)
        contacts.extend(urls)

        # Deduplicate while preserving order
        unique_contacts = []
        for c in contacts:
            if c not in unique_contacts:
                unique_contacts.append(c)

        return unique_contacts

    @classmethod
    def _extract_city(cls, text: str) -> Optional[str]:
        """Extract city name if mentioned."""
        for city in IRANIAN_CITIES:
            if city in text:
                return city
        return None

    @classmethod
    def _extract_remote_type(cls, text: str) -> str:
        """Extract remote preference."""
        text_lower = text.lower()
        if any(w in text_lower for w in ["دورکاری", "دورکار", "کاملا ریموت", "remote"]):
            return "remote"
        if any(w in text_lower for w in ["هیبرید", "ترکیبی", "hybrid"]):
            return "hybrid"
        if any(w in text_lower for w in ["حضوری", "on-site", "onsite"]):
            return "on_site"
        return "any"

    @classmethod
    def _extract_salary(cls, text: str) -> Optional[int]:
        """Extract stated salary floor in IRR if present."""
        # e.g., "50 میلیون تومان", "50.5 میلیون تومان" or "50,000,000 تومان"
        m = re.search(r"(\d+(?:[.,،٬٫]\d+)*)\s*(میلیون)?\s*(تومان|ریال)", text)
        if not m:
            return None
        number, millions, unit = m.groups()
        rials = 10 if unit == "تومان" else 1
        if millions:
            whole = re.sub(r"[.,،٬٫]", ".", number)
            if whole.count(".") > 1:
                return None
            return int(Decimal(whole) * 1_000_000 * rials)
        return int(re.sub(r"[.,،٬٫]", "", number)) * rials

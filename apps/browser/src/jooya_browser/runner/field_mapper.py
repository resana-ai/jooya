"""
Deterministic ATS Field Mapper & Sensitive Inquiry Detector — T084 [US9]

Enforces FR-037:
  "System MUST detect unknown required fields, military service inquiries,
   or sensitive questions and halt automation to prompt the user."

Maps web application form inputs against verified candidate facts (`UserFact`)
using deterministic label and attribute heuristics for Iranian and international ATS portals.
Halts automation immediately on sensitive questions (military, marital, salary, national ID)
or unmapped required fields, formatting a conversational prompt for the candidate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from py_common.logging import get_logger

logger = get_logger("jooya_browser.runner.field_mapper")

# Regex heuristics for sensitive inquiries (FR-037)
SENSITIVE_PATTERNS = {
    "military_service": [
        r"نظام\s*وظیفه",
        r"سربازی",
        r"پایان\s*خدمت",
        r"معافیت",
        r"military\s*service",
        r"military\s*status",
        r"conscription",
    ],
    "marital_status": [
        r"وضعیت\s*ت[اأ]هل",
        r"مجرد",
        r"متاهل",
        r"متأهل",
        r"marital\s*status",
        r"marital",
    ],
    "salary_expectation": [
        r"حقوق\s*(?:درخواستی|پیشنهادی|مدنظر|مورد\s*انتظار)",
        r"میزان\s*حقوق",
        r"دستپزد\s*پیشنهادی",
        r"expected\s*salary",
        r"desired\s*salary",
        r"salary\s*expectation",
        r"compensation\s*expectation",
    ],
    "national_id": [
        r"کد\s*ملی",
        r"شماره\s*ملی",
        r"شماره\s*شناسنامه",
        r"national\s*id",
        r"ssn",
        r"identity\s*number",
    ],
    "religion": [
        r"مذهب",
        r"دین",
        r"اعتقادات",
        r"religion",
    ],
}

# Standard ATS field recognition rules
STANDARD_FIELD_RULES = {
    "full_name": [
        r"^(?:نام\s*و\s*نام\s*خانوادگی|نام\s*کامل|name|full[_\s]?name|applicant[_\s]?name)$",
        r"name",
    ],
    "first_name": [
        r"^(?:نام|first[_\s]?name|fname)$",
    ],
    "last_name": [
        r"^(?:نام\s*خانوادگی|فامیلی|last[_\s]?name|lname|surname)$",
    ],
    "email": [
        r"^(?:ایمیل|پست\s*الکترونیک|email|e-mail|contact[_\s]?email)$",
        r"email",
    ],
    "phone": [
        r"^(?:شماره\s*تماس|شماره\s*موبایل|تلفن|موبایل|phone|mobile|cell|telephone)$",
        r"phone|mobile",
    ],
    "city": [
        r"^(?:شهر|محل\s*سکونت|استان|city|location|province|residence)$",
        r"city|location",
    ],
    "linkedin": [
        r"^(?:لینکدین|پروفایل\s*لینکدین|linkedin|linkedin[_\s]?url)$",
        r"linkedin",
    ],
    "github": [
        r"^(?:گیت[_\s]?هاب|github|github[_\s]?url)$",
        r"github",
    ],
    "resume": [
        r"^(?:رزومه|فایل\s*رزومه|پیوست\s*رزومه|resume|cv|attachment|curriculum[_\s]?vitae)$",
        r"resume|cv",
    ],
    "cover_letter": [
        r"^(?:انگیزه[_\s]?نامه|توضیحات|پیام|cover[_\s]?letter|message|notes|about[_\s]?you)$",
        r"cover[_\s]?letter|message",
    ],
}


@dataclass
class FormField:
    """Descriptor of an input field found in a web form."""
    name: str = ""
    id: str = ""
    label: str = ""
    field_type: str = "text"  # 'text', 'email', 'tel', 'file', 'textarea', 'select', 'radio'
    required: bool = False
    placeholder: str = ""
    options: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.id and self.name:
            self.id = self.name
        elif not self.name and self.id:
            self.name = self.id


@dataclass
class MappedField:
    """A field deterministically mapped to a candidate's verified fact."""
    field: FormField
    fact_key: str
    value: Any
    confidence: float = 1.0


@dataclass
class SensitiveInquiry:
    """A field requiring human seeker intervention before proceeding."""
    field: FormField
    inquiry_type: str  # 'military_service', 'marital_status', 'salary_expectation', 'national_id', 'unknown_required'
    prompt_fa: str
    prompt_en: str


@dataclass
class FieldMappingPlan:
    """Execution plan for filling form fields in a sandboxed browser."""
    mapped_fields: List[MappedField] = field(default_factory=list)
    sensitive_inquiries: List[SensitiveInquiry] = field(default_factory=list)
    unmapped_optional_fields: List[FormField] = field(default_factory=list)

    @property
    def should_halt(self) -> bool:
        """Halts automation if any sensitive inquiry or unmapped required field is detected."""
        return len(self.sensitive_inquiries) > 0

    @property
    def halt_reason(self) -> Optional[str]:
        if not self.should_halt:
            return None
        inquiry_types = [si.inquiry_type for si in self.sensitive_inquiries]
        return f"Halted due to sensitive inquiries or missing required fields: {', '.join(inquiry_types)}"


class ATSFieldMapper:
    """
    Analyzes web application form fields and deterministically binds verified facts.
    """

    @classmethod
    def map_form_fields(
        cls,
        fields: List[FormField],
        candidate_facts: Dict[str, Any],
    ) -> FieldMappingPlan:
        """
        Inspect all form fields and generate a safe mapping plan.
        """
        mapped: List[MappedField] = []
        sensitive: List[SensitiveInquiry] = []
        unmapped_optional: List[FormField] = []

        for f in fields:
            combined_label = f"{f.label} {f.name} {f.id} {f.placeholder}".strip().lower()

            # 1. Check for sensitive inquiries (FR-037)
            sensitive_type = cls._detect_sensitive_inquiry(combined_label)
            if sensitive_type:
                logger.info("Sensitive inquiry detected on form field", field_name=f.name, type=sensitive_type)
                sensitive.append(cls._create_sensitive_inquiry(f, sensitive_type))
                continue

            # 2. Match standard ATS fields against candidate facts
            fact_key, value = cls._resolve_fact_mapping(f, combined_label, candidate_facts)

            if fact_key and value is not None:
                mapped.append(MappedField(field=f, fact_key=fact_key, value=value))
            elif f.required:
                # Required field that cannot be mapped from verified facts -> halt automation
                logger.warning("Unmapped required field encountered", field_name=f.name, label=f.label)
                sensitive.append(cls._create_sensitive_inquiry(f, "unknown_required"))
            else:
                # Optional unmapped field can be safely omitted
                unmapped_optional.append(f)

        return FieldMappingPlan(
            mapped_fields=mapped,
            sensitive_inquiries=sensitive,
            unmapped_optional_fields=unmapped_optional,
        )

    @classmethod
    def _detect_sensitive_inquiry(cls, text: str) -> Optional[str]:
        """Check if label or name matches sensitive question patterns."""
        for inq_type, patterns in SENSITIVE_PATTERNS.items():
            for pat in patterns:
                if re.search(pat, text, re.IGNORECASE):
                    return inq_type
        return None

    @classmethod
    def _create_sensitive_inquiry(cls, f: FormField, inquiry_type: str) -> SensitiveInquiry:
        """Generate respectful, localized prompts for human input."""
        label_display = f.label or f.placeholder or f.name

        prompts = {
            "military_service": (
                f"فرم کارفرما وضعیت سربازی («{label_display}») را پرسیده است. وضعیت شما چیست؟",
                f"The employer form asks for your military service status ('{label_display}'). Please state your status:",
            ),
            "marital_status": (
                f"فرم کارفرما وضعیت تأهل («{label_display}») را پرسیده است. چه جوابی بنویسیم؟",
                f"The application asks for marital status ('{label_display}'). How would you like to respond?",
            ),
            "salary_expectation": (
                f"کارفرما پرسیده چه حقوقی می‌خواهید («{label_display}»). مبلغ را بنویسید:",
                f"The employer requested your salary expectation ('{label_display}'). Please specify your desired amount:",
            ),
            "national_id": (
                f"فرم کد ملی یا شمارهٔ شناسایی («{label_display}») می‌خواهد. آن را بنویسید:",
                f"The form requires a National ID ('{label_display}'). Please provide this information:",
            ),
            "religion": (
                f"فرم کارفرما سؤالی دربارهٔ دین یا اعتقاد («{label_display}») دارد. می‌خواهید جواب بدهید؟",
                f"The form contains a religion/belief inquiry ('{label_display}'). How would you like to proceed?",
            ),
            "unknown_required": (
                f"پر کردن «{label_display}» در فرم الزامی است و شما هنوز چیزی درباره‌اش نگفته‌اید. چه بنویسیم؟",
                f"Unknown required field '{label_display}' found without a verified fact. Please provide the required value:",
            ),
        }

        fa_msg, en_msg = prompts.get(
            inquiry_type,
            (
                f"جواب سؤال «{label_display}» را تأیید کنید:",
                f"Inquiry '{label_display}' requires your explicit input:",
            ),
        )

        return SensitiveInquiry(
            field=f,
            inquiry_type=inquiry_type,
            prompt_fa=fa_msg,
            prompt_en=en_msg,
        )

    @classmethod
    def _resolve_fact_mapping(
        cls,
        f: FormField,
        combined_label: str,
        facts: Dict[str, Any],
    ) -> Tuple[Optional[str], Any]:
        """Resolve field to fact key and extract value."""
        # 1. Full name
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["full_name"]):
            name_val = facts.get("full_name") or facts.get("name")
            if not name_val and ("first_name" in facts or "last_name" in facts):
                name_val = f"{facts.get('first_name', '')} {facts.get('last_name', '')}".strip()
            return ("full_name", name_val)

        # 2. First name / Last name split
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["first_name"]):
            return ("first_name", facts.get("first_name") or facts.get("name", "").split(" ")[0])

        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["last_name"]):
            parts = facts.get("name", "").split(" ")
            return ("last_name", facts.get("last_name") or (parts[-1] if len(parts) > 1 else ""))

        # 3. Email
        if f.field_type == "email" or any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["email"]):
            return ("email", facts.get("email"))

        # 4. Phone
        if f.field_type == "tel" or any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["phone"]):
            return ("phone", facts.get("phone") or facts.get("mobile"))

        # 5. City
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["city"]):
            return ("city", facts.get("city") or facts.get("location"))

        # 6. LinkedIn
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["linkedin"]):
            return ("linkedin", facts.get("linkedin") or facts.get("linkedin_url"))

        # 7. GitHub
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["github"]):
            return ("github", facts.get("github") or facts.get("github_url"))

        # 8. Resume upload
        if f.field_type == "file" or any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["resume"]):
            return ("resume_path", facts.get("resume_path") or facts.get("resume_asset_id"))

        # 9. Cover Letter / Intro
        if any(re.search(p, combined_label, re.IGNORECASE) for p in STANDARD_FIELD_RULES["cover_letter"]):
            return ("cover_letter", facts.get("cover_letter") or facts.get("message"))

        return (None, None)

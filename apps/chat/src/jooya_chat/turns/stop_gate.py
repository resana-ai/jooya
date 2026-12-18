import re

# Pre-LLM Deterministic Lexical Matchers
STOP_COMMANDS_EXACT = {
    "/stop",
    "stop",
    "halt",
    "abort",
    "kill",
    "pause",
    "emergency stop",
    "بس کن",
    "بس‌کن",
    "متوقف شو",
    "متوقف کن",
    "استوپ",
    "وایسا",
    "کنسل",
    "لغو همه",
    "لغو",
}

RESUME_COMMANDS_EXACT = {
    "/resume",
    "resume",
    "unpause",
    "start",
    "ادامه بده",
    "فعال شو",
    "شروع کن",
    "ادامه",
}


def normalize_command_text(text: str) -> str:
    """
    Clean text for deterministic command matching:
    - Lowercase
    - Persian character normalization (ی / ک)
    - Punctuation removal
    - Extra whitespace stripping
    """
    if not text:
        return ""

    t = text.strip().lower()

    # Persian normalizations
    t = t.replace("ي", "ی").replace("ك", "ک")
    t = t.replace("\u200c", " ")  # replace ZWNJ with space for uniform matching

    # Strip surrounding punctuation like !, ., ?, /
    t = re.sub(r"^[!?.،؛\s]+|[!?.،؛\s]+$", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


class LexicalStopGate:
    """
    Deterministic Pre-LLM Emergency Brake.
    Intercepts user commands BEFORE dispatch to probabilistic LLM.
    Guarantees <5 second response time and unconditional execution.
    """

    @staticmethod
    def is_stop_command(message: str) -> bool:
        """Evaluate if the message is an emergency stop directive."""
        if not message:
            return False

        clean = normalize_command_text(message)

        # Check raw trimmed as well for leading slash
        raw_clean = message.strip().lower()
        if raw_clean.startswith("/stop"):
            return True

        if clean in STOP_COMMANDS_EXACT:
            return True

        # Check with ZWNJ removed entirely
        zwnj_stripped = clean.replace(" ", "")
        for cmd in STOP_COMMANDS_EXACT:
            if zwnj_stripped == cmd.replace(" ", ""):
                return True

        return False

    @staticmethod
    def is_resume_command(message: str) -> bool:
        """Evaluate if the message is a resume directive."""
        if not message:
            return False

        clean = normalize_command_text(message)
        raw_clean = message.strip().lower()
        if raw_clean.startswith("/resume"):
            return True

        if clean in RESUME_COMMANDS_EXACT:
            return True

        zwnj_stripped = clean.replace(" ", "")
        for cmd in RESUME_COMMANDS_EXACT:
            if zwnj_stripped == cmd.replace(" ", ""):
                return True

        return False

    @staticmethod
    def get_stop_acknowledgment(locale: str = "fa") -> str:
        """Deterministic acknowledgment message returned when stop is engaged."""
        if locale == "fa":
            return (
                "جویا متوقف شد. هر چه هنوز فرستاده نشده بود لغو شد و جست‌وجو هم متوقف شد.\n"
                "برای شروع دوباره، /resume را بفرستید."
            )
        return (
            "Jooya is paused. Everything that had not been sent is cancelled, and the search has "
            "stopped too.\nSend /resume to start again."
        )

    @staticmethod
    def get_resume_acknowledgment(locale: str = "fa") -> str:
        """Deterministic acknowledgment message returned when operations are resumed."""
        if locale == "fa":
            return "جویا دوباره کار می‌کند. درخواست‌هایی که با توقف لغو شدند، برنمی‌گردند."
        return "Jooya is working again. Applications the stop cancelled stay cancelled."


from jooya_chat.turns.stop_gate import LexicalStopGate


def test_lexical_stop_commands_english():
    assert LexicalStopGate.is_stop_command("/stop") is True
    assert LexicalStopGate.is_stop_command("stop") is True
    assert LexicalStopGate.is_stop_command("STOP") is True
    assert LexicalStopGate.is_stop_command("  stop!  ") is True
    assert LexicalStopGate.is_stop_command("/stop all") is True
    assert LexicalStopGate.is_stop_command("abort") is True
    assert LexicalStopGate.is_stop_command("halt") is True
    assert LexicalStopGate.is_stop_command("kill") is True
    assert LexicalStopGate.is_stop_command("pause") is True
    assert LexicalStopGate.is_stop_command("emergency stop") is True


def test_lexical_stop_commands_persian():
    assert LexicalStopGate.is_stop_command("بس کن") is True
    assert LexicalStopGate.is_stop_command("بس‌کن") is True  # with ZWNJ
    assert LexicalStopGate.is_stop_command("بس کن!") is True
    assert LexicalStopGate.is_stop_command("متوقف شو") is True
    assert LexicalStopGate.is_stop_command("متوقف کن") is True
    assert LexicalStopGate.is_stop_command("استوپ") is True
    assert LexicalStopGate.is_stop_command("وایسا") is True
    assert LexicalStopGate.is_stop_command("کنسل") is True
    assert LexicalStopGate.is_stop_command("لغو همه") is True


def test_lexical_resume_commands():
    assert LexicalStopGate.is_resume_command("/resume") is True
    assert LexicalStopGate.is_resume_command("resume") is True
    assert LexicalStopGate.is_resume_command("  resume!  ") is True
    assert LexicalStopGate.is_resume_command("/resume all") is True
    assert LexicalStopGate.is_resume_command("ادامه بده") is True
    assert LexicalStopGate.is_resume_command("فعال شو") is True
    assert LexicalStopGate.is_resume_command("شروع کن") is True


def test_non_stop_messages_do_not_trigger():
    non_stop = [
        "من تجربه پیاده‌سازی سرویس stopwatch را دارم.",
        "سلام، دنبال کار پایتون و فست‌ای‌پی‌آی در تهران هستم.",
        "آیا در پروژه‌های قبلی خود سابقه کار تیمی داشته‌اید؟ بله، ۴ سال.",
        "برای من شغل‌های دورکاری مناسب پیدا کن.",
        "رزومه من را بررسی کن.",
    ]
    for msg in non_stop:
        assert LexicalStopGate.is_stop_command(msg) is False
        assert LexicalStopGate.is_resume_command(msg) is False


def test_acknowledgment_messages():
    ack_fa = LexicalStopGate.get_stop_acknowledgment(locale="fa")
    assert "جویا متوقف شد" in ack_fa
    assert "/resume" in ack_fa

    ack_en = LexicalStopGate.get_stop_acknowledgment(locale="en")
    assert "Jooya is paused" in ack_en
    assert "/resume" in ack_en

    res_fa = LexicalStopGate.get_resume_acknowledgment(locale="fa")
    assert "جویا دوباره کار می‌کند" in res_fa

    res_en = LexicalStopGate.get_resume_acknowledgment(locale="en")
    assert "Jooya is working again" in res_en

import uuid

from jooya_api.models.blocked_employer import (
    BlockedEmployer,
    is_employer_blocked,
    normalize_employer_name,
)


def test_persian_corporate_normalization():
    # Suffix and prefix removal
    assert normalize_employer_name("شرکت مهندسی فناوری اسنپ") == "اسنپ"
    assert normalize_employer_name("گروه دیجی‌کالا سهامی خاص") == "دیجی کالا"
    assert normalize_employer_name("هلدینگ فناپ با مسئولیت محدود") == "فناپ"
    assert normalize_employer_name("مجموعه کافه بازار") == "کافه بازار"
    assert normalize_employer_name("صنایع ارتباطی پایا") == "ارتباطی پایا"


def test_english_corporate_normalization():
    assert normalize_employer_name("Google Inc.") == "google"
    assert normalize_employer_name("Microsoft Corporation") == "microsoft"
    assert normalize_employer_name("Amazon LLC") == "amazon"
    assert normalize_employer_name("Snapp Group Co.") == "snapp"


def test_arabic_and_zwnj_normalization():
    # ي -> ی, ك -> ک, ة -> ه
    assert normalize_employer_name("شركت ديجي‌كالا") == "دیجی کالا"
    assert normalize_employer_name("فروشگاه اينترنتي ديجي كالا") == "فروشگاه اینترنتی دیجی کالا"
    assert normalize_employer_name("دانش‌بنیان") == "دانش بنیان"


def test_is_employer_blocked_matching():
    seeker_id = uuid.uuid4()
    blocked_list = [
        BlockedEmployer(
            seeker_id=seeker_id,
            employer_name="شرکت مهندسی اسنپ",
            normalized_name="اسنپ",
            domains=["snapp.cab", "snapp.ir"],
            is_current_employer=True,
        ),
        BlockedEmployer(
            seeker_id=seeker_id,
            employer_name="گروه دیجی‌کالا",
            normalized_name="دیجی کالا",
            domains=["digikala.com"],
            is_current_employer=False,
        ),
    ]

    # Exact match
    assert is_employer_blocked(blocked_list, "اسنپ") is True

    # Variations with prefixes/suffixes
    assert is_employer_blocked(blocked_list, "شرکت اسنپ سهامی خاص") is True
    assert is_employer_blocked(blocked_list, "دیجی‌کالا") is True
    assert is_employer_blocked(blocked_list, "هلدینگ دیجی کالا") is True

    # Domain match
    assert is_employer_blocked(blocked_list, "موسسه ناشناس", domain="https://career.snapp.cab/job/12") is True
    assert is_employer_blocked(blocked_list, "استخدام ناشناس", domain="digikala.com") is True

    # Non-blocked employers must pass
    assert is_employer_blocked(blocked_list, "کافه بازار") is False
    assert is_employer_blocked(blocked_list, "بانک سامان", domain="https://samanbank.ir") is False
    assert is_employer_blocked(blocked_list, "شرکت تپسی", domain="tapsi.ir") is False

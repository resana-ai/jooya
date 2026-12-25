from jooya_api.ai.pii import PIIMasker, to_ascii_digits


def test_to_ascii_digits():
    persian = "۰۱۲۳۴۵۶۷۸۹"
    assert to_ascii_digits(persian) == "0123456789"


def test_pii_masking_mobile():
    masker = PIIMasker()
    text = "شماره من 09123456789 است و تلفن دیگر ۰۹۳۵۱۲۳۴۵۶۷ می‌باشد."
    masked = masker.mask_text(text)
    assert "09123456789" not in masked
    assert "[PHONE_MASKED]" in masked


def test_pii_masking_email():
    masker = PIIMasker()
    text = "ایمیل من candidate@example.com است."
    masked = masker.mask_text(text)
    assert "candidate@example.com" not in masked
    assert "[EMAIL_MASKED]" in masked


def test_pii_masking_sheba():
    masker = PIIMasker()
    text = "شماره شبا: IR120120000000001234567890 است."
    masked = masker.mask_text(text)
    assert "120120000000001234567890" not in masked
    assert "[IBAN_MASKED]" in masked


def test_pii_mask_messages():
    masker = PIIMasker()
    messages = [
        {"role": "user", "content": "تماس بگیرید با 09121112233"},
        {"role": "system", "content": "شما دستیار هستید"},
    ]
    masked = masker.mask_messages(messages)
    assert "09121112233" not in masked[0]["content"]
    assert "[PHONE_MASKED]" in masked[0]["content"]
    assert masked[1]["content"] == "شما دستیار هستید"

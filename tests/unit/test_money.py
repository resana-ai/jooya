"""Pay as an assistant sends it: toman, whole, and never a guess."""

import pytest
from py_common.money import in_words, rials, whole_digits


@pytest.mark.parametrize("said", [25_000_000, "25000000", "25,000,000", "۲۵۰۰۰۰۰۰", "۲۵٬۰۰۰٬۰۰۰"])
def test_toman_becomes_rials(said):
    assert rials(whole_digits(said), "https://jooya.test/settings") == 250_000_000


@pytest.mark.parametrize("said", [0, 25, 35, 25_000, 250_000_000, 350_000_000])
def test_a_dropped_million_and_rials_sent_as_toman_are_refused(said):
    with pytest.raises(ValueError, match="25000000 for 25 million toman.*https://jooya.test/settings"):
        rials(said, "https://jooya.test/settings")


def test_what_is_not_a_number_is_left_for_the_refusal():
    assert whole_digits("25 million") == "25 million" and whole_digits("²⁵") == "²⁵"


@pytest.mark.parametrize(
    ("toman", "words"),
    [
        (25_000_000, "25 million toman a month (۲۵ میلیون تومان در ماه)"),
        (32_500_000, "32 million 500 thousand toman a month (۳۲ میلیون و ۵۰۰ هزار تومان در ماه)"),
        (25, "25 toman a month (۲۵ تومان در ماه)"),
    ],
)
def test_an_amount_in_words(toman, words):
    assert in_words(toman) == words

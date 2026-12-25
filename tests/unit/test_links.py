"""Only a complete web address of an opening is kept or shown."""

import pytest
from py_common.links import web_address


@pytest.mark.parametrize("address", ["https://jobinja.ir/jobs/1?ref=a", "http://jobs.test/کارشناس", " https://jobs.test/1 "])
def test_a_web_address_stays_as_it_is(address):
    assert web_address(address) == address.strip()


@pytest.mark.parametrize(
    "address",
    [
        "javascript:alert(1)",
        "JavaScript://jobs.test/%0aalert(1)",
        "java\nscript:alert(1)",
        "data:text/html,<b>x</b>",
        "file:///etc/passwd",
        "digikala.com/jobs/1",
        "//digikala.com/jobs/1",
        "https://",
        "https://[broken",
        "https://jobs.test/a b",
        "https://jobs.test/" + "a" * 1024,
        "",
        None,
        7,
    ],
)
def test_anything_else_is_left_out(address):
    assert web_address(address) is None

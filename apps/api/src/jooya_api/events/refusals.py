"""Which failures say something about the record itself, and which only that a service is away."""

from py_common.core_client import CoreError
from sqlalchemy.exc import DataError, IntegrityError

# 401 is Jooya's own sign-in; the other three ask to come back later
COME_BACK = {401, 408, 425, 429}
KAFKA = {"MessageSizeTooLargeError", "InvalidTopicError"}


def lasting(exc: Exception) -> bool:
    """Trying this record again cannot help until somebody changes something."""
    if isinstance(exc, CoreError):
        return 400 <= exc.status < 500 and exc.status not in COME_BACK
    broken = (AttributeError, DataError, IntegrityError, LookupError, TypeError, ValueError)
    return isinstance(exc, broken) or type(exc).__name__ in KAFKA

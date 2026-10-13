"""Email addresses are stored and compared in one normal form: NFKC, trimmed and lower-cased.

Lower-casing the local part is stricter than RFC 5321, but common mail providers treat it as case-insensitive, and a
single normal form prevents duplicate accounts that differ only in case.
"""

import re
import unicodedata

from app.models.accounts import MAX_EMAIL_LENGTH

# Deliberately simple: one "@", a local part of 1-64 characters, a dotted domain, no whitespace.
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+$")


class InvalidEmailError(ValueError):
    pass


def normalise_email(raw: str) -> str:
    email = unicodedata.normalize("NFKC", raw).strip().lower()
    control = any(unicodedata.category(c).startswith("C") for c in email)
    if len(email) > MAX_EMAIL_LENGTH or control or not _EMAIL_RE.match(email):
        raise InvalidEmailError("Enter a valid email address.")
    return email

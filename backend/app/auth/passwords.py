"""Password hashing with Argon2id (argon2-cffi defaults: 64 MiB memory, 3 iterations, 4 lanes; RFC 9106 profile).

`verify_password` does the same work whether or not the account exists (a dummy hash is verified for unknown
emails), so response timing doesn't reveal which emails are registered.
"""

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128

_hasher = PasswordHasher()


class WeakPasswordError(ValueError):
    pass


def check_password_rules(password: str, email: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise WeakPasswordError(f"Use a password of {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters.")
    if password.strip().lower() == email or len(set(password)) < 4:
        raise WeakPasswordError("Choose a password that isn't your email address or a few repeated characters.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash("timing-equaliser-not-a-real-password")


def verify_password(password_hash: str | None, password: str) -> bool:
    """True only for a matching hash. With password_hash=None (unknown email) the same work is done, then False."""
    try:
        matched = _hasher.verify(password_hash or _dummy_hash(), password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return matched and password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)

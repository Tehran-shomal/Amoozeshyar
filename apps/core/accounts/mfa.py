"""Cryptographic primitives for authenticator-app MFA.

Secrets are encrypted at rest with a dedicated Fernet key supplied outside
source control. This module deliberately does not implement enrollment,
recovery, or login policy; those flows must add replay protection and rate
limiting before MFA is enabled for accounts.
"""
import base64
import hashlib
import hmac
import struct
import time
import secrets

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


TOTP_INTERVAL_SECONDS = 30
TOTP_DIGITS = 6
TOTP_ISSUER = "Amoozeshyar"


def _fernet():
    key = getattr(settings, "MFA_ENCRYPTION_KEY", "")
    if not key:
        raise ImproperlyConfigured(
            "MFA_ENCRYPTION_KEY must be configured before MFA secrets can be stored."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise ImproperlyConfigured("MFA_ENCRYPTION_KEY is not a valid Fernet key.") from exc


def generate_totp_secret():
    """Generate a 160-bit Base32 secret compatible with authenticator apps."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def encrypt_totp_secret(secret):
    if not isinstance(secret, str) or not secret:
        raise ValueError("A non-empty TOTP secret is required.")
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_totp_secret(encrypted_secret):
    try:
        return _fernet().decrypt(encrypted_secret.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeEncodeError, ValueError) as exc:
        raise ValueError("The stored MFA secret cannot be decrypted.") from exc


def totp_code(secret, timestamp=None):
    """Return the RFC 6238 six-digit code for a Base32 secret."""
    timestamp = time.time() if timestamp is None else float(timestamp)
    normalized = secret.strip().upper()
    padded = normalized + ("=" * ((8 - len(normalized) % 8) % 8))
    key = base64.b32decode(padded, casefold=True)
    counter = int(timestamp // TOTP_INTERVAL_SECONDS)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % (10 ** TOTP_DIGITS):0{TOTP_DIGITS}d}"


def matching_totp_step(secret, submitted_code, timestamp=None, valid_window=1):
    """Return the matched counter step, or None, for replay-safe persistence."""
    if not isinstance(submitted_code, str):
        return None
    code = submitted_code.strip()
    if len(code) != TOTP_DIGITS or not code.isascii() or not code.isdigit():
        return None
    if not isinstance(valid_window, int) or valid_window < 0 or valid_window > 2:
        raise ValueError("valid_window must be an integer between 0 and 2.")
    now = time.time() if timestamp is None else float(timestamp)
    current_step = int(now // TOTP_INTERVAL_SECONDS)
    for step in range(current_step - valid_window, current_step + valid_window + 1):
        expected = totp_code(secret, timestamp=step * TOTP_INTERVAL_SECONDS)
        if hmac.compare_digest(expected, code):
            return step
    return None


def verify_totp_code(secret, submitted_code, timestamp=None, valid_window=1):
    """Constant-time TOTP check; callers must separately prevent code replay."""
    return matching_totp_step(secret, submitted_code, timestamp, valid_window) is not None


def authenticator_uri(secret, account_label):
    """Build an otpauth URI; callers must never log or expose it after setup."""
    from urllib.parse import quote

    label = quote(f"{TOTP_ISSUER}:{account_label}", safe="")
    return (
        f"otpauth://totp/{label}?secret={quote(secret)}"
        f"&issuer={quote(TOTP_ISSUER)}&algorithm=SHA1"
        f"&digits={TOTP_DIGITS}&period={TOTP_INTERVAL_SECONDS}"
    )

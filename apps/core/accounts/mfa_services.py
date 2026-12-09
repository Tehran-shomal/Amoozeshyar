"""Transactional lifecycle services for authenticator-app MFA."""
import secrets
import time

from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.accounts.mfa import (
    decrypt_totp_secret, encrypt_totp_secret, generate_totp_secret,
    matching_totp_step,
)
from apps.core.models import MFARecoveryCode, PersonMFADevice

RECOVERY_CODE_COUNT = 10


def _normalize_recovery_code(value):
    if not isinstance(value, str):
        return ""
    return value.replace("-", "").replace(" ", "").strip().upper()


@transaction.atomic
def start_mfa_enrollment(person):
    """Create a pending encrypted secret; return plaintext only once to the caller."""
    device = PersonMFADevice.objects.select_for_update().filter(person=person).first()
    if device and device.is_enabled:
        raise ValidationError("Disable the existing MFA device before enrolling again.")
    secret = generate_totp_secret()
    ciphertext = encrypt_totp_secret(secret)
    if device is None:
        device = PersonMFADevice.objects.create(person=person, secret_ciphertext=ciphertext)
    else:
        device.secret_ciphertext = ciphertext
        device.is_enabled = False
        device.confirmed_at = None
        device.last_used_step = None
        device.save(update_fields=["secret_ciphertext", "is_enabled", "confirmed_at", "last_used_step", "updated_at"])
        device.recovery_codes.all().delete()
    return device, secret


@transaction.atomic
def confirm_mfa_enrollment(person, submitted_code, timestamp=None):
    device = PersonMFADevice.objects.select_for_update().filter(person=person).first()
    if device is None or device.is_enabled:
        raise ValidationError("No pending MFA enrollment exists.")
    secret = decrypt_totp_secret(device.secret_ciphertext)
    now = time.time() if timestamp is None else float(timestamp)
    step = matching_totp_step(secret, submitted_code, timestamp=now, valid_window=1)
    if step is None:
        raise ValidationError("The authenticator code is invalid or expired.")
    device.is_enabled = True
    device.confirmed_at = timezone.now()
    device.last_used_step = step
    device.save(update_fields=["is_enabled", "confirmed_at", "last_used_step", "updated_at"])
    recovery_codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = secrets.token_hex(5).upper()
        code = f"{raw[:5]}-{raw[5:]}"
        recovery_codes.append(code)
        MFARecoveryCode.objects.create(device=device, code_hash=make_password(raw))
    return recovery_codes


@transaction.atomic
def consume_mfa_code(person, submitted_code, timestamp=None):
    """Consume a fresh TOTP counter or one recovery code; transaction locks the device."""
    device = PersonMFADevice.objects.select_for_update().filter(person=person, is_enabled=True).first()
    if device is None:
        return False
    secret = decrypt_totp_secret(device.secret_ciphertext)
    now = time.time() if timestamp is None else float(timestamp)
    step = matching_totp_step(secret, submitted_code, timestamp=now, valid_window=1)
    if step is not None:
        if device.last_used_step is not None and step <= device.last_used_step:
            return False
        device.last_used_step = step
        device.save(update_fields=["last_used_step", "updated_at"])
        return True
    candidate = _normalize_recovery_code(submitted_code)
    if len(candidate) != 10 or not candidate.isalnum():
        return False
    for item in device.recovery_codes.select_for_update().filter(used_at__isnull=True):
        if check_password(candidate, item.code_hash):
            item.used_at = timezone.now()
            item.save(update_fields=["used_at"])
            return True
    return False


@transaction.atomic
def disable_mfa(person):
    device = PersonMFADevice.objects.select_for_update().filter(person=person).first()
    if device is None:
        return False
    device.delete()
    return True

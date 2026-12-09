import base64
import hashlib
import hmac
import struct
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from apps.core.accounts import mfa


TEST_FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


class MFASecretEncryptionTests(SimpleTestCase):
    @override_settings(MFA_ENCRYPTION_KEY=TEST_FERNET_KEY)
    def test_secret_round_trips_without_being_stored_as_plaintext(self):
        secret = mfa.generate_totp_secret()
        encrypted = mfa.encrypt_totp_secret(secret)

        self.assertNotEqual(encrypted, secret)
        self.assertEqual(mfa.decrypt_totp_secret(encrypted), secret)

    @override_settings(MFA_ENCRYPTION_KEY="")
    def test_missing_dedicated_encryption_key_fails_closed(self):
        with self.assertRaises(ImproperlyConfigured):
            mfa.encrypt_totp_secret("JBSWY3DPEHPK3PXP")

    @override_settings(MFA_ENCRYPTION_KEY=TEST_FERNET_KEY)
    def test_tampered_ciphertext_is_rejected(self):
        encrypted = mfa.encrypt_totp_secret("JBSWY3DPEHPK3PXP")
        index = len(encrypted) - 8
        replacement = "A" if encrypted[index] != "A" else "B"
        tampered = encrypted[:index] + replacement + encrypted[index + 1:]
        with self.assertRaises(ValueError):
            mfa.decrypt_totp_secret(tampered)


class TOTPTests(SimpleTestCase):
    # RFC 6238 Appendix B test secret, represented as Base32.
    SECRET = base64.b32encode(b"12345678901234567890").decode("ascii").rstrip("=")

    def test_rfc_6238_sha1_vector_at_unix_time_59(self):
        # RFC 6238's SHA1 test vector uses 8 digits; verify the shared HOTP
        # truncation independently and then assert our six-digit formatting.
        counter = struct.pack(">Q", 1)
        digest = hmac.new(b"12345678901234567890", counter, hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
        self.assertEqual(f"{binary % 10**8:08d}", "94287082")
        self.assertEqual(mfa.totp_code(self.SECRET, timestamp=59), "287082")

    def test_code_is_accepted_in_current_time_step(self):
        code = mfa.totp_code(self.SECRET, timestamp=90)
        self.assertTrue(mfa.verify_totp_code(self.SECRET, code, timestamp=90, valid_window=0))

    def test_adjacent_time_step_is_accepted_with_default_window(self):
        adjacent = mfa.totp_code(self.SECRET, timestamp=120)
        self.assertTrue(mfa.verify_totp_code(self.SECRET, adjacent, timestamp=90))

    def test_old_code_is_rejected_outside_allowed_window(self):
        old = mfa.totp_code(self.SECRET, timestamp=30)
        self.assertFalse(mfa.verify_totp_code(self.SECRET, old, timestamp=150, valid_window=1))

    def test_malformed_codes_are_rejected(self):
        for value in ("12345", "1234567", "12a456", "", None, "۱۲۳۴۵۶"):
            self.assertFalse(mfa.verify_totp_code(self.SECRET, value, timestamp=90))

    def test_window_is_bounded(self):
        with self.assertRaises(ValueError):
            mfa.verify_totp_code(self.SECRET, "000000", timestamp=90, valid_window=3)

    def test_authenticator_uri_has_standard_parameters(self):
        uri = mfa.authenticator_uri(self.SECRET, "person@example.com")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        self.assertIn("issuer=Amoozeshyar", uri)
        self.assertIn("algorithm=SHA1", uri)
        self.assertIn("digits=6", uri)
        self.assertIn("period=30", uri)

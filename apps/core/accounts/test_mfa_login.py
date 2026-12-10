import base64
import json
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from apps.core.accounts.mfa import encrypt_totp_secret, generate_totp_secret, totp_code
from apps.core.models import Person, PersonMFADevice, Role, UserAccount, SecurityAuditEvent

@override_settings(MFA_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"))
class MFALoginAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.person = Person.objects.create_user(
            username="mfa-user", password="StrongPassword!123",
            first_name="MFA", last_name="User", email="mfa@example.com",
            national_id="0099911122", birth_date="2000-01-01", birth_place="Test",
        )
        role = Role.objects.create(role_name="دانشجو")
        cls.account = UserAccount.objects.create(
            person=cls.person, role=role, username="mfa-alias", password="legacy",
        )

    def enable_device(self):
        secret = generate_totp_secret()
        PersonMFADevice.objects.create(
            person=self.person, secret_ciphertext=encrypt_totp_secret(secret), is_enabled=True,
        )
        return secret

    def post_json(self, path, payload):
        return self.client.post(path, data=json.dumps(payload), content_type="application/json")

    def test_password_alone_does_not_create_authenticated_session_when_mfa_enabled(self):
        # NFSP07 / NFSP12: a second factor is required after an account enrolls in MFA.
        self.enable_device()
        response = self.post_json("/api/accounts/login/", {
            "username": "mfa-user", "password": "StrongPassword!123",
        })
        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.json()["mfa_required"])
        self.assertEqual(self.client.get("/api/accounts/me/").status_code, 401)
        self.assertFalse(SecurityAuditEvent.objects.filter(event_type="login_succeeded").exists())

    def test_valid_totp_completes_login_and_records_mfa_success(self):
        secret = self.enable_device()
        response = self.post_json("/api/accounts/login/", {
            "username": "mfa-user", "password": "StrongPassword!123",
        })
        self.assertEqual(response.status_code, 202)
        verified = self.post_json("/api/accounts/login/mfa/", {"code": totp_code(secret)})
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.json()["user"]["username"], "mfa-user")
        self.assertEqual(self.client.get("/api/accounts/me/").status_code, 200)
        event = SecurityAuditEvent.objects.get(event_type="login_succeeded")
        self.assertTrue(event.success)
        self.assertEqual(event.metadata, {"mfa": True})

    def test_invalid_mfa_attempts_expire_challenge(self):
        self.enable_device()
        self.assertEqual(self.post_json("/api/accounts/login/", {
            "username": "mfa-user", "password": "StrongPassword!123",
        }).status_code, 202)
        for _ in range(5):
            response = self.post_json("/api/accounts/login/mfa/", {"code": "000000"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.get("/api/accounts/me/").status_code, 401)
        self.assertFalse(self.client.session.get("mfa_login_challenge"))

    def test_authenticated_user_can_enroll_and_receive_recovery_codes_once(self):
        self.client.force_login(self.person)
        rejected = self.post_json("/api/accounts/mfa/enrollment/start/", {"password": "wrong"})
        self.assertEqual(rejected.status_code, 401)
        self.assertFalse(PersonMFADevice.objects.filter(person=self.person).exists())
        started = self.post_json("/api/accounts/mfa/enrollment/start/", {
            "password": "StrongPassword!123",
        })
        self.assertEqual(started.status_code, 200)
        self.assertIn("no-store", started["Cache-Control"])
        secret = started.json()["secret"]
        self.assertIn("otpauth://totp/", started.json()["otpauth_uri"])
        qr_uri = started.json()["qr_code_data_uri"]
        self.assertTrue(qr_uri.startswith("data:image/svg+xml;base64,"))
        qr_svg = base64.b64decode(qr_uri.split(",", 1)[1]).decode("utf-8")
        self.assertIn("<svg", qr_svg)
        self.assertNotIn(secret, qr_svg)
        confirmed = self.post_json("/api/accounts/mfa/enrollment/confirm/", {
            "code": totp_code(secret),
        })
        self.assertEqual(confirmed.status_code, 200)
        self.assertTrue(confirmed.json()["enabled"])
        self.assertEqual(len(confirmed.json()["recovery_codes"]), 10)
        self.assertTrue(PersonMFADevice.objects.get(person=self.person).is_enabled)

    def test_disabling_mfa_requires_password_reauthentication(self):
        self.enable_device()
        self.client.force_login(self.person)
        rejected = self.post_json("/api/accounts/mfa/disable/", {"password": "wrong"})
        self.assertEqual(rejected.status_code, 401)
        self.assertTrue(PersonMFADevice.objects.filter(person=self.person).exists())
        accepted = self.post_json("/api/accounts/mfa/disable/", {"password": "StrongPassword!123"})
        self.assertEqual(accepted.status_code, 200)
        self.assertFalse(PersonMFADevice.objects.filter(person=self.person).exists())

    def test_security_settings_page_renders_mfa_controls_and_status_is_private(self):
        self.client.force_login(self.person)
        page = self.client.get("/api/portal/pages/settings/")
        self.assertEqual(page.status_code, 200)
        html = page.json()["html"]
        self.assertIn("data-mfa-settings", html)
        self.assertIn("data-mfa-start", html)
        status = self.client.get("/api/accounts/mfa/status/")
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()["enabled"])

    def test_mfa_status_requires_authentication(self):
        response = self.client.get("/api/accounts/mfa/status/")
        self.assertEqual(response.status_code, 401)

    def test_mfa_failure_budget_applies_across_new_sessions(self):
        self.enable_device()
        for _ in range(10):
            SecurityAuditEvent.objects.create(
                event_type="mfa_login_failed", actor=self.person, success=False,
                ip_address="192.0.2.10", metadata={"attempt": 1},
            )
        self.assertEqual(self.post_json("/api/accounts/login/", {
            "username": "mfa-user", "password": "StrongPassword!123",
        }).status_code, 202)
        response = self.post_json("/api/accounts/login/mfa/", {"code": "000000"})
        self.assertEqual(response.status_code, 429)
        self.assertFalse(self.client.session.get("mfa_login_challenge"))

    def test_html_fallback_uses_the_same_cross_session_mfa_limit(self):
        import time
        self.enable_device()
        for _ in range(10):
            SecurityAuditEvent.objects.create(
                event_type="mfa_login_failed", actor=self.person, success=False,
                ip_address="192.0.2.11", metadata={"attempt": 1},
            )
        session = self.client.session
        session["mfa_login_challenge"] = {
            "person_id": self.person.pk, "account_id": self.account.pk,
            "remember_me": True, "created_at": int(time.time()), "attempts": 0,
        }
        session.save()
        response = self.client.post("/login/", {"mfa_code": "000000"})
        self.assertEqual(response.status_code, 429)
        self.assertFalse(self.client.session.get("mfa_login_challenge"))

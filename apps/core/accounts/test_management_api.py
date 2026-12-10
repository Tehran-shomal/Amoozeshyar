import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Person, Role, UserAccount


class RoleAccountManagementAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Person.objects.create_superuser(
            username="role-api-admin", password="Admin@123456", first_name="مدیر",
            last_name="آزمون", email="role-admin@example.com", national_id="9980000001",
            birth_date=date(1980, 1, 1), birth_place="تهران",
        )
        cls.person = Person.objects.create_user(
            username="role-api-person", password="Person@123456", first_name="کاربر",
            last_name="آزمون", email="role-person@example.com", national_id="9980000002",
            birth_date=date(2000, 1, 1), birth_place="تهران",
        )
        cls.student_role = Role.objects.create(role_name="دانشجو")
        cls.teacher_role = Role.objects.create(role_name="استاد")

    def setUp(self):
        self.client.force_login(self.admin)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_admin_can_create_role_account_with_unusable_password(self):
        response = self.post_json(reverse("accounts:role-account-create"), {
            "person_id": self.person.pk, "role_id": self.student_role.pk, "username": "role-api-alias",
        })
        self.assertEqual(response.status_code, 201, response.content)
        account = UserAccount.objects.get(pk=response.json()["account"]["id"])
        self.assertEqual(account.password, "!")
        self.assertEqual(account.username, "role-api-alias")
        self.assertNotIn("password", response.json()["account"])

    def test_role_account_alias_must_not_collide_with_person_username(self):
        response = self.post_json(reverse("accounts:role-account-create"), {
            "person_id": self.person.pk, "role_id": self.student_role.pk, "username": self.admin.username,
        })
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "username_unavailable")

    def test_person_cannot_receive_duplicate_account_for_same_role(self):
        UserAccount.objects.create(person=self.person, role=self.student_role, username="existing-alias", password="!")
        response = self.post_json(reverse("accounts:role-account-create"), {
            "person_id": self.person.pk, "role_id": self.student_role.pk, "username": "new-alias",
        })
        self.assertEqual(response.status_code, 409)

    def test_admin_can_list_and_update_role_account(self):
        account = UserAccount.objects.create(person=self.person, role=self.student_role, username="managed-alias", password="!")
        listing = self.client.get(reverse("accounts:role-accounts"), {"person_id": self.person.pk})
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["count"], 1)
        update = self.client.patch(
            reverse("accounts:role-account-update", args=[account.pk]),
            data=json.dumps({"role_id": self.teacher_role.pk, "is_active": False}),
            content_type="application/json",
        )
        self.assertEqual(update.status_code, 200, update.content)
        account.refresh_from_db()
        self.assertEqual(account.role, self.teacher_role)
        self.assertFalse(account.is_active)

    def test_non_admin_cannot_manage_role_accounts(self):
        self.client.force_login(self.person)
        response = self.client.get(reverse("accounts:role-accounts"))
        self.assertEqual(response.status_code, 403)

    def test_create_rejects_extra_fields(self):
        response = self.post_json(reverse("accounts:role-account-create"), {"person_id": self.person.pk, "role_id": self.student_role.pk, "username": "extra-field-alias", "extra": True})
        self.assertEqual(response.status_code, 400)

    def test_last_admin_account_cannot_be_demoted(self):
        admin_role = Role.objects.create(role_name="مدیر سامانه")
        account = UserAccount.objects.create(person=self.admin, role=admin_role, username="sole-admin-alias", password="!")
        response = self.client.patch(reverse("accounts:role-account-update", args=[account.pk]), data=json.dumps({"role_id": self.student_role.pk}), content_type="application/json")
        self.assertEqual(response.status_code, 409)
        account.refresh_from_db()
        self.assertEqual(account.role, admin_role)

    def test_last_admin_account_cannot_be_disabled(self):
        admin_role = Role.objects.create(role_name="Administrator")
        account = UserAccount.objects.create(person=self.admin, role=admin_role, username="sole-admin-disable", password="!")
        response = self.client.patch(reverse("accounts:role-account-update", args=[account.pk]), data=json.dumps({"is_active": False}), content_type="application/json")
        self.assertEqual(response.status_code, 409)
        account.refresh_from_db()
        self.assertTrue(account.is_active)

    def test_non_superuser_cannot_assign_admin_role(self):
        operator = Person.objects.create_user(username="ordinary-admin-operator", first_name="مدیر", last_name="اپراتور", email="ordinary-operator@example.com", national_id="9980000003", birth_date=date(1985, 1, 1), birth_place="تهران")
        admin_role = Role.objects.create(role_name="مدیر سامانه")
        UserAccount.objects.create(person=operator, role=admin_role, username="ordinary-admin-alias", password="!")
        self.client.force_login(operator)
        response = self.post_json(reverse("accounts:role-account-create"), {"person_id": self.person.pk, "role_id": admin_role.pk, "username": "blocked-admin-alias"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(UserAccount.objects.filter(username="blocked-admin-alias").exists())

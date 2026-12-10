from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Notification, Person, Role, UserAccount


class NotificationAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.person = Person.objects.create_user(username="notice-user", password="TestPassword@123", first_name="اعلان", last_name="کاربر", email="notice-user@example.com", national_id="9920000011", birth_date=date(1990, 1, 1), birth_place="تهران")
        cls.other = Person.objects.create_user(username="notice-other", password="TestPassword@123", first_name="دیگر", last_name="کاربر", email="notice-other@example.com", national_id="9920000012", birth_date=date(1991, 1, 1), birth_place="تهران")
        role = Role.objects.create(role_name="کاربر اعلان")
        cls.account = UserAccount.objects.create(person=cls.person, role=role, username="notice-account", password="unused")
        cls.other_account = UserAccount.objects.create(person=cls.other, role=role, username="notice-other-account", password="unused")

    def setUp(self):
        self.client.force_login(self.person)

    def test_anonymous_user_is_rejected(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("notifications:list")).status_code, 401)

    def test_user_sees_only_own_notifications(self):
        Notification.objects.create(user=self.account, title="خودی", message="پیام")
        Notification.objects.create(user=self.other_account, title="دیگری", message="پیام")
        response = self.client.get(reverse("notifications:list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([x["title"] for x in response.json()["notifications"]], ["خودی"])

    def test_user_can_mark_own_notification_read(self):
        item = Notification.objects.create(user=self.account, title="عنوان", message="متن")
        response = self.client.post(reverse("notifications:read", args=[item.pk]))
        self.assertEqual(response.status_code, 200)
        item.refresh_from_db()
        self.assertTrue(item.is_read)
        self.assertIsNotNone(item.read_at)

    def test_user_cannot_mark_another_users_notification_read(self):
        item = Notification.objects.create(user=self.other_account, title="عنوان", message="متن")
        response = self.client.post(reverse("notifications:read", args=[item.pk]))
        self.assertEqual(response.status_code, 404)

    def test_read_all_updates_only_current_person(self):
        own = Notification.objects.create(user=self.account, title="خودی", message="متن")
        foreign = Notification.objects.create(user=self.other_account, title="دیگری", message="متن")
        response = self.client.post(reverse("notifications:read-all"))
        self.assertEqual(response.status_code, 200)
        own.refresh_from_db(); foreign.refresh_from_db()
        self.assertTrue(own.is_read)
        self.assertFalse(foreign.is_read)

import json

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Person, Role, UserAccount, Classroom


class ClassroomAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Person.objects.create_user(
            username="class-admin", password="Test@Password123", first_name="Admin",
            last_name="Class", email="class-admin@example.com", national_id="8800000001",
            birth_date="1990-01-01", birth_place="Test City",
        )
        cls.admin_role = Role.objects.create(role_name="admin")
        cls.admin_account = UserAccount.objects.create(
            person=cls.admin, role=cls.admin_role, username="class-admin-account", password="unused"
        )
        cls.student = Person.objects.create_user(
            username="class-student", password="Test@Password123", first_name="Student",
            last_name="Class", email="class-student@example.com", national_id="8800000002",
            birth_date="2000-01-01", birth_place="Test City",
        )
        cls.student_role = Role.objects.create(role_name="student")
        cls.student_account = UserAccount.objects.create(
            person=cls.student, role=cls.student_role, username="class-student-account", password="unused"
        )
        cls.room = Classroom.objects.create(
            building_name="Main Building", room_number="101", capacity=30, classroom_type="lecture"
        )

    def login_as(self, person, account):
        self.client.force_login(person)
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_anonymous_and_non_admin_users_are_rejected(self):
        url = reverse("classroom:classroom-list")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.login_as(self.student, self.student_account)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

    def test_admin_can_list_search_and_paginate_classrooms(self):
        self.login_as(self.admin, self.admin_account)
        Classroom.objects.create(
            building_name="Science Building", room_number="202", capacity=45, classroom_type="lab"
        )
        response = self.client.get(reverse("classroom:classroom-list") + "?search=Science&page=1&page_size=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["classrooms"][0]["building_name"], "Science Building")

    def test_admin_can_create_detail_patch_and_delete_classroom(self):
        self.login_as(self.admin, self.admin_account)
        created = self.post_json(reverse("classroom:classroom-create"), {
            "building_name": "Library", "room_number": "L2", "capacity": 60,
            "classroom_type": "study",
        })
        self.assertEqual(created.status_code, 201)
        room_id = created.json()["classroom"]["id"]
        detail = self.client.get(reverse("classroom:classroom-detail", args=[room_id]))
        self.assertEqual(detail.status_code, 200)
        patched = self.client.patch(
            reverse("classroom:classroom-update", args=[room_id]),
            data=json.dumps({"capacity": 80}), content_type="application/json",
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["classroom"]["capacity"], 80)
        deleted = self.client.delete(reverse("classroom:classroom-delete", args=[room_id]))
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(Classroom.objects.filter(pk=room_id).exists())

    def test_invalid_capacity_and_empty_fields_are_rejected(self):
        self.login_as(self.admin, self.admin_account)
        invalid_capacity = self.post_json(reverse("classroom:classroom-create"), {
            "building_name": "Lab", "room_number": "1", "capacity": True,
            "classroom_type": "lab",
        })
        empty_name = self.post_json(reverse("classroom:classroom-create"), {
            "building_name": " ", "room_number": "1", "capacity": 10,
            "classroom_type": "lab",
        })
        self.assertEqual(invalid_capacity.status_code, 400)
        self.assertEqual(empty_name.status_code, 400)

    def test_pagination_limits_and_invalid_parameters_are_rejected(self):
        self.login_as(self.admin, self.admin_account)
        invalid = self.client.get(reverse("classroom:classroom-list") + "?page=zero")
        excessive = self.client.get(reverse("classroom:classroom-list") + "?page_size=101")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(excessive.status_code, 400)

    def test_patch_preserves_unspecified_fields(self):
        self.login_as(self.admin, self.admin_account)
        response = self.client.patch(
            reverse("classroom:classroom-update", args=[self.room.pk]),
            data=json.dumps({"capacity": 55}), content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.room.refresh_from_db()
        self.assertEqual(self.room.capacity, 55)
        self.assertEqual(self.room.building_name, "Main Building")

    def test_missing_classroom_returns_404(self):
        self.login_as(self.admin, self.admin_account)
        response = self.client.get(reverse("classroom:classroom-detail", args=[999999]))
        self.assertEqual(response.status_code, 404)

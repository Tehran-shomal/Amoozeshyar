import json
from datetime import date, datetime, time, timezone
from django.test import TestCase
from django.urls import reverse
from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
from apps.core.models import (
    AcademicManagementScope, Classroom, Constant, CourseOffering, Department, Faculty, Field,
    Lesson, LessonGroups, OnlineClass, ParkingPasses, Person, Role,
    Teacher, Term, UserAccount,
)


class CampusOperationsAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Person.objects.create_user(username="campus-admin", password="Test@123456", first_name="مدیر", last_name="سیستم", email="campus-admin@example.com", national_id="9913000201", birth_date=date(1980, 1, 1), birth_place="تهران")
        cls.student = Person.objects.create_user(username="campus-student", password="Test@123456", first_name="دانشجو", last_name="پارکینگ", email="campus-student@example.com", national_id="9913000202", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.teacher_person = Person.objects.create_user(username="campus-teacher", password="Test@123456", first_name="استاد", last_name="آنلاین", email="campus-teacher@example.com", national_id="9913000203", birth_date=date(1980, 1, 1), birth_place="تهران")
        cls.admin_role = Role.objects.create(role_name="admin")
        cls.admin_account = UserAccount.objects.create(person=cls.admin, role=cls.admin_role, username="campus-admin-account", password="unused")
        faculty = Faculty.objects.create(faculty_name="دانشکده عملیات", faculty_code="COP")
        department = Department.objects.create(faculty=faculty, department_name="گروه عملیات", department_code="COP")
        cls.faculty = faculty
        cls.department = department
        field = Field.objects.create(department=department, field_name="رشته عملیات", field_code="COP")
        cls.teacher = Teacher.objects.create(person=cls.teacher_person, teacher_code="COP-T1", department=department, hire_date=date(2010, 1, 1))
        cls.group = LessonGroups.objects.create(name="گروه آزمایشی", created_by=cls.admin, teacher=cls.teacher)
        cls.group.members.add(cls.student)
        cls.pass_row = ParkingPasses.objects.create(parking_pass_code="COP-PASS-1", owner=cls.student, expiration_date=date(2030, 1, 1), charge=100)
        semester = Constant.objects.create(category="semester", code="first", label="اول")
        cls.term = Term.objects.create(term_code="COP-1405", semester=semester, academic_year="1405-1406", start_date=date(2026, 9, 1), end_date=date(2027, 1, 30), registration_start=datetime(2026, 8, 1, tzinfo=timezone.utc), registration_end=datetime(2026, 8, 15, tzinfo=timezone.utc), add_drop_start=datetime(2026, 8, 16, tzinfo=timezone.utc), add_drop_end=datetime(2026, 8, 20, tzinfo=timezone.utc), emergency_drop_start=datetime(2026, 8, 21, tzinfo=timezone.utc), emergency_drop_end=datetime(2026, 8, 25, tzinfo=timezone.utc))
        lesson = Lesson.objects.create(lesson_code="COP-L1", title="درس آنلاین", theory_units=2, department=department)
        classroom = Classroom.objects.create(building_name="ساختمان", room_number="101", capacity=30, classroom_type="ordinary")
        cls.offering = CourseOffering.objects.create(lesson=lesson, term=cls.term, teacher=cls.teacher, capacity=30, start_time=time(9), end_time=time(11), classroom=classroom)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def login_admin_account(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = self.admin_account.pk
        session.save()

    def test_constants_require_login_and_return_active_values(self):
        Constant.objects.create(category="sample", code="active", label="فعال", is_active=True)
        Constant.objects.create(category="sample", code="inactive", label="غیرفعال", is_active=False)
        self.assertEqual(self.client.get(reverse("campus_operations:constants")).status_code, 401)
        self.client.force_login(self.student)
        result = self.client.get(reverse("campus_operations:constants"), {"category": "sample"}).json()["constants"]
        self.assertEqual([x["code"] for x in result], ["active"])

    def test_admin_can_create_constant_and_role(self):
        self.login_admin_account()
        constant = self.post_json(reverse("campus_operations:constant-create"), {"category": "api_test", "code": "one", "label": "یک"})
        role = self.post_json(reverse("campus_operations:role-create"), {"role_name": "auditor", "description": "بازرس"})
        self.assertEqual(constant.status_code, 201)
        self.assertEqual(role.status_code, 201)

    def test_non_admin_cannot_manage_roles(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("campus_operations:roles")).status_code, 403)

    def test_teacher_sees_only_own_lesson_groups(self):
        self.client.force_login(self.teacher_person)
        response = self.client.get(reverse("campus_operations:lesson-groups"))
        self.assertEqual([x["id"] for x in response.json()["lesson_groups"]], [self.group.pk])

    def test_parking_pass_is_visible_only_to_owner(self):
        self.client.force_login(self.student)
        rows = self.client.get(reverse("campus_operations:parking-passes")).json()["parking_passes"]
        self.assertEqual([x["id"] for x in rows], [self.pass_row.pk])
        self.client.force_login(self.teacher_person)
        self.assertEqual(self.client.get(reverse("campus_operations:parking-passes")).json()["parking_passes"], [])

    def test_assigned_teacher_can_create_online_class(self):
        self.client.force_login(self.teacher_person)
        response = self.post_json(reverse("campus_operations:online-class-create"), {"offering_id": self.offering.pk, "title": "جلسه اول", "start_at": "2026-12-10T09:00:00+00:00", "end_at": "2026-12-10T10:00:00+00:00", "meeting_link": "https://meet.example.com/class/1"})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(OnlineClass.objects.count(), 1)

    def test_other_teacher_cannot_create_online_class_for_offering(self):
        other = Person.objects.create_user(username="campus-other-teacher", password="Test@123456", first_name="استاد", last_name="دیگر", email="campus-other@example.com", national_id="9913000204", birth_date=date(1980, 1, 1), birth_place="تهران")
        self.client.force_login(other)
        response = self.post_json(reverse("campus_operations:online-class-create"), {"offering_id": self.offering.pk, "title": "جلسه", "start_at": "2026-12-10T09:00:00+00:00", "end_at": "2026-12-10T10:00:00+00:00", "meeting_link": "https://meet.example.com/class/1"})
        self.assertEqual(response.status_code, 403)

    def test_online_class_rejects_non_https_meeting_link(self):
        self.client.force_login(self.teacher_person)
        response = self.post_json(reverse("campus_operations:online-class-create"), {"offering_id": self.offering.pk, "title": "جلسه", "start_at": "2026-12-10T09:00:00+00:00", "end_at": "2026-12-10T10:00:00+00:00", "meeting_link": "http://meet.example.com"})
        self.assertEqual(response.status_code, 400)

    def _manager_account(self, role_name, username):
        person = Person.objects.create_user(username=username, password="Test@123456", first_name="مدیر", last_name="آموزشی", email=f"{username}@example.com", national_id="99000000" + str(10 + UserAccount.objects.count()).zfill(2), birth_date=date(1980, 1, 1), birth_place="تهران")
        role, _ = Role.objects.get_or_create(role_name=role_name)
        return UserAccount.objects.create(person=person, role=role, username=username + "-account", password="unused")

    def test_admin_can_create_list_update_and_delete_faculty_scope(self):
        self.login_admin_account()
        account = self._manager_account("faculty_manager", "scope-faculty")
        response = self.post_json(reverse("campus_operations:academic-scope-create"), {"user_account_id": account.pk, "faculty_id": self.faculty.pk})
        self.assertEqual(response.status_code, 201, response.content)
        scope_id = response.json()["academic_scope"]["id"]
        self.assertEqual(self.client.get(reverse("campus_operations:academic-scopes")).json()["academic_scopes"][0]["id"], scope_id)
        updated = self.client.patch(reverse("campus_operations:academic-scope-update", args=[scope_id]), data=json.dumps({"faculty_id": self.faculty.pk}), content_type="application/json")
        self.assertEqual(updated.status_code, 200, updated.content)
        deleted = self.client.delete(reverse("campus_operations:academic-scope-delete", args=[scope_id]))
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(AcademicManagementScope.objects.filter(pk=scope_id).exists())

    def test_department_manager_must_receive_department_scope(self):
        self.login_admin_account()
        account = self._manager_account("department_manager", "scope-department")
        invalid = self.post_json(reverse("campus_operations:academic-scope-create"), {"user_account_id": account.pk, "faculty_id": self.faculty.pk})
        self.assertEqual(invalid.status_code, 400)
        valid = self.post_json(reverse("campus_operations:academic-scope-create"), {"user_account_id": account.pk, "department_id": self.department.pk})
        self.assertEqual(valid.status_code, 201, valid.content)

    def test_scope_rejects_non_manager_and_duplicate_accounts(self):
        self.login_admin_account()
        invalid = self.post_json(reverse("campus_operations:academic-scope-create"), {"user_account_id": self.admin_account.pk, "faculty_id": self.faculty.pk})
        self.assertEqual(invalid.status_code, 400)
        account = self._manager_account("faculty_manager", "scope-duplicate")
        payload = {"user_account_id": account.pk, "faculty_id": self.faculty.pk}
        self.assertEqual(self.post_json(reverse("campus_operations:academic-scope-create"), payload).status_code, 201)
        self.assertEqual(self.post_json(reverse("campus_operations:academic-scope-create"), payload).status_code, 409)

    def test_non_admin_cannot_manage_academic_scopes(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("campus_operations:academic-scopes")).status_code, 403)
        self.assertEqual(self.post_json(reverse("campus_operations:academic-scope-create"), {}).status_code, 403)

    def test_constant_and_role_admin_apis_reject_unknown_fields(self):
        self.login_admin_account()
        constant = self.post_json(reverse("campus_operations:constant-create"), {
            "category": "secure_test", "code": "safe", "label": "مقدار", "created_at": "spoofed",
        })
        role = self.post_json(reverse("campus_operations:role-create"), {
            "role_name": "auditor-secure", "is_superuser": True,
        })
        self.assertEqual(constant.status_code, 400)
        self.assertEqual(role.status_code, 400)

    def test_role_api_rejects_duplicate_names_case_insensitively(self):
        self.login_admin_account()
        first = self.post_json(reverse("campus_operations:role-create"), {"role_name": "API Auditor"})
        second = self.post_json(reverse("campus_operations:role-create"), {"role_name": "api auditor"})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)


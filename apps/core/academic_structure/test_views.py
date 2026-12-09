import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import (
    AcademicManagementScope,
    Constant,
    Curriculum,
    Department,
    Faculty,
    Field,
    Lesson,
    Person,
    Prerequisite,
    Role,
    Student,
    Teacher,
    UserAccount,
)


class AcademicStructureAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.faculty_a = Faculty.objects.create(faculty_name="Engineering", faculty_code="ENG")
        cls.faculty_b = Faculty.objects.create(faculty_name="Arts", faculty_code="ART")
        cls.department_a = Department.objects.create(
            faculty=cls.faculty_a, department_name="Computer Science", department_code="CS"
        )
        cls.department_b = Department.objects.create(
            faculty=cls.faculty_b, department_name="History", department_code="HIS"
        )
        cls.field_a = Field.objects.create(
            department=cls.department_a, field_name="Software Engineering", field_code="SE"
        )
        cls.field_b = Field.objects.create(
            department=cls.department_b, field_name="History", field_code="HIST"
        )
        cls.lesson_a = Lesson.objects.create(
            department=cls.department_a, lesson_code="CS101", title="Programming",
            theory_units=3, practical_units=0,
        )
        cls.lesson_b = Lesson.objects.create(
            department=cls.department_b, lesson_code="HI101", title="World History",
            theory_units=2, practical_units=0,
        )
        cls.lesson_type = Constant.objects.create(
            category="lesson_type", code="theory", label="Theory"
        )
        cls.prereq_type = Constant.objects.create(
            category="prerequisite_type", code="required", label="Required"
        )
        cls.level = Constant.objects.create(
            category="educational_level", code="bachelor", label="Bachelor"
        )
        cls.people = {}
        cls.accounts = {}
        for role_code, role_label in [
            ("admin", "admin"),
            ("faculty_manager", "faculty_manager"),
            ("department_manager", "department_manager"),
            ("student", "student"),
            ("professor", "professor"),
            ("outsider", "registrar"),
        ]:
            person = Person.objects.create_user(
                username=f"{role_code}-user", password="Test@Password123",
                first_name=role_code, last_name="Tester", email=f"{role_code}@example.com",
                national_id=f"99000000{len(cls.people):02d}",
                birth_date=date(2000, 1, 1), birth_place="Test City",
            )
            role = Role.objects.create(role_name=role_label)
            account = UserAccount.objects.create(
                person=person, role=role, username=f"{role_code}-account", password="unused"
            )
            cls.people[role_code] = person
            cls.accounts[role_code] = account

        AcademicManagementScope.objects.create(
            user_account=cls.accounts["faculty_manager"], faculty=cls.faculty_a
        )
        AcademicManagementScope.objects.create(
            user_account=cls.accounts["department_manager"], department=cls.department_a
        )
        Student.objects.create(
            person=cls.people["student"], student_code="S-100", educational_level=cls.level,
            field=cls.field_a, application_date=date(2022, 9, 1),
        )
        Curriculum.objects.create(
            field=cls.field_a, lesson=cls.lesson_a, recommended_term=1, calculated_units=3,
        )
        Teacher.objects.create(
            person=cls.people["professor"], teacher_code="T-100", department=cls.department_a,
            hire_date=date(2018, 1, 1),
        )

    def login_as(self, role):
        self.client.force_login(self.people[role])
        session = self.client.session
        session["user_account_id"] = self.accounts[role].pk
        session.save()

    def post_json(self, url, payload):
        return self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )

    def test_anonymous_access_is_rejected(self):
        response = self.client.get(reverse("academic_structure:faculty-list"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")

    def test_registrar_role_without_academic_permission_is_rejected(self):
        self.login_as("outsider")
        response = self.client.get(reverse("academic_structure:faculty-list"))
        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_update_and_deactivate_faculty(self):
        self.login_as("admin")
        created = self.post_json(reverse("academic_structure:faculty-create"), {
            "faculty_name": "Medicine", "faculty_code": "MED"
        })
        self.assertEqual(created.status_code, 201)
        faculty_id = created.json()["faculty"]["id"]
        updated = self.client.patch(
            reverse("academic_structure:faculty-update", args=[faculty_id]),
            data=json.dumps({"faculty_name": "Medical Sciences"}),
            content_type="application/json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["faculty"]["faculty_name"], "Medical Sciences")
        deactivated = self.client.post(reverse("academic_structure:faculty-deactivate", args=[faculty_id]))
        self.assertEqual(deactivated.status_code, 200)
        self.assertFalse(Faculty.objects.get(pk=faculty_id).is_active)

    def test_student_can_read_only_active_academic_structure_in_own_field(self):
        self.login_as("student")
        response = self.client.get(reverse("academic_structure:lesson-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([x["id"] for x in response.json()["lessons"]], [self.lesson_a.pk])
        denied = self.post_json(reverse("academic_structure:lesson-create"), {
            "lesson_code": "CS102", "title": "Algorithms", "theory_units": 3,
            "department_id": self.department_a.pk,
        })
        self.assertEqual(denied.status_code, 403)

    def test_faculty_manager_is_limited_to_its_faculty_for_reads_and_writes(self):
        self.login_as("faculty_manager")
        listing = self.client.get(reverse("academic_structure:department-list"))
        self.assertEqual([x["id"] for x in listing.json()["departments"]], [self.department_a.pk])
        denied = self.post_json(reverse("academic_structure:department-create"), {
            "faculty_id": self.faculty_b.pk, "department_name": "Physics", "department_code": "PHY"
        })
        self.assertEqual(denied.status_code, 404)
        allowed = self.post_json(reverse("academic_structure:department-create"), {
            "faculty_id": self.faculty_a.pk, "department_name": "Mathematics", "department_code": "MATH"
        })
        self.assertEqual(allowed.status_code, 201)

    def test_department_manager_can_manage_only_fields_in_its_department(self):
        self.login_as("department_manager")
        allowed = self.post_json(reverse("academic_structure:field-create"), {
            "department_id": self.department_a.pk, "field_name": "AI", "field_code": "AI"
        })
        self.assertEqual(allowed.status_code, 201)
        denied = self.post_json(reverse("academic_structure:field-create"), {
            "department_id": self.department_b.pk, "field_name": "Art History", "field_code": "AH"
        })
        self.assertEqual(denied.status_code, 404)
        faculty_write = self.post_json(reverse("academic_structure:faculty-create"), {
            "faculty_name": "New Faculty", "faculty_code": "NEW"
        })
        self.assertEqual(faculty_write.status_code, 403)

    def test_professor_reads_only_own_department_and_cannot_write(self):
        self.login_as("professor")
        response = self.client.get(reverse("academic_structure:lesson-list"))
        self.assertEqual([x["id"] for x in response.json()["lessons"]], [self.lesson_a.pk])
        denied = self.post_json(reverse("academic_structure:field-create"), {
            "department_id": self.department_a.pk, "field_name": "Robotics", "field_code": "ROB"
        })
        self.assertEqual(denied.status_code, 403)

    def test_student_cannot_discover_inactive_or_out_of_scope_records(self):
        self.lesson_a.is_active = False
        self.lesson_a.save(update_fields=["is_active"])
        self.login_as("student")
        response = self.client.get(reverse("academic_structure:lesson-detail", args=[self.lesson_a.pk]))
        outside = self.client.get(reverse("academic_structure:lesson-detail", args=[self.lesson_b.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(outside.status_code, 404)

    def test_admin_can_manage_lessons_without_exposing_hard_delete(self):
        # FUAD04: maintain lesson catalogue while preserving records referenced by academic history.
        self.login_as("admin")
        created = self.post_json(reverse("academic_structure:lesson-create"), {
            "lesson_code": "CS303", "title": "Database Systems",
            "theory_units": 3, "practical_units": 1,
            "department_id": self.department_a.pk,
        })
        self.assertEqual(created.status_code, 201)
        lesson_id = created.json()["lesson"]["id"]

        updated = self.client.patch(
            reverse("academic_structure:lesson-update", args=[lesson_id]),
            data=json.dumps({"title": "Advanced Database Systems"}),
            content_type="application/json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["lesson"]["title"], "Advanced Database Systems")

        deactivated = self.client.post(
            reverse("academic_structure:lesson-deactivate", args=[lesson_id])
        )
        self.assertEqual(deactivated.status_code, 200)
        self.assertFalse(Lesson.objects.get(pk=lesson_id).is_active)

        # No DELETE route exists: academic lesson records are retained, not physically removed.
        deleted = self.client.delete(
            reverse("academic_structure:lesson-detail", args=[self.lesson_a.pk])
        )
        self.assertEqual(deleted.status_code, 405)
        self.assertTrue(Lesson.objects.filter(pk=self.lesson_a.pk).exists())

    def test_invalid_units_and_unknown_fields_are_rejected(self):
        self.login_as("admin")
        invalid_units = self.post_json(reverse("academic_structure:lesson-create"), {
            "lesson_code": "CS200", "title": "Zero Unit", "theory_units": 0,
            "practical_units": 0, "department_id": self.department_a.pk,
        })
        unknown = self.post_json(reverse("academic_structure:lesson-create"), {
            "lesson_code": "CS201", "title": "Secure Coding", "theory_units": 3,
            "department_id": self.department_a.pk, "is_admin": True,
        })
        self.assertEqual(invalid_units.status_code, 400)
        self.assertEqual(unknown.status_code, 400)

    def test_prerequisite_rejects_self_reference_and_accepts_valid_pair(self):
        self.login_as("admin")
        self_reference = self.post_json(reverse("academic_structure:prerequisite-create"), {
            "lesson_id": self.lesson_a.pk, "prerequisite_lesson_id": self.lesson_a.pk,
        })
        self.assertEqual(self_reference.status_code, 400)
        valid = self.post_json(reverse("academic_structure:prerequisite-create"), {
            "lesson_id": self.lesson_a.pk, "prerequisite_lesson_id": self.lesson_b.pk,
            "prerequisite_type_id": self.prereq_type.pk,
        })
        self.assertEqual(valid.status_code, 201)
        self.assertEqual(Prerequisite.objects.count(), 1)

    def test_prerequisite_put_requires_both_lesson_references(self):
        prerequisite = Prerequisite.objects.create(
            lesson=self.lesson_a,
            prerequisite_lesson=self.lesson_b,
            prerequisite_type=self.prereq_type,
        )
        self.login_as("admin")

        response = self.client.put(
            reverse("academic_structure:prerequisite-update", args=[prerequisite.pk]),
            data=json.dumps({"lesson_id": self.lesson_a.pk}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "missing_field")
        prerequisite.refresh_from_db()
        self.assertEqual(prerequisite.prerequisite_lesson_id, self.lesson_b.pk)

    def test_prerequisite_patch_remains_partial(self):
        prerequisite = Prerequisite.objects.create(
            lesson=self.lesson_a,
            prerequisite_lesson=self.lesson_b,
            prerequisite_type=self.prereq_type,
        )
        self.login_as("admin")

        response = self.client.patch(
            reverse("academic_structure:prerequisite-update", args=[prerequisite.pk]),
            data=json.dumps({"prerequisite_type_id": None}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        prerequisite.refresh_from_db()
        self.assertIsNone(prerequisite.prerequisite_type_id)

    def test_prerequisite_relationship_is_hidden_if_either_lesson_is_out_of_scope(self):
        prerequisite = Prerequisite.objects.create(
            lesson=self.lesson_a, prerequisite_lesson=self.lesson_b, prerequisite_type=self.prereq_type
        )
        self.login_as("professor")
        response = self.client.get(reverse("academic_structure:prerequisite-detail", args=[prerequisite.pk]))
        self.assertEqual(response.status_code, 404)

    def test_duplicate_codes_return_conflict_instead_of_server_error(self):
        self.login_as("admin")
        response = self.post_json(reverse("academic_structure:faculty-create"), {
            "faculty_name": "Duplicate Engineering", "faculty_code": "ENG"
        })
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "duplicate_record")

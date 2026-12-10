import json
from datetime import date, timedelta
from django.test import TestCase
from django.urls import reverse
from apps.core.models import Constant, Department, Faculty, Field, Internship, InternshipRequest, Person, Role, Student, UserAccount


class InternshipAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.kind = Constant.objects.create(category="internship_request_type", code="internship_letter", label="نامه کارآموزی")
        cls.status = Constant.objects.create(category="review_status", code="pending", label="در انتظار")
        faculty = Faculty.objects.create(faculty_name="دانشکده کارآموزی", faculty_code="INA")
        department = Department.objects.create(faculty=faculty, department_name="گروه کارآموزی", department_code="INA")
        field = Field.objects.create(department=department, field_name="رشته کارآموزی", field_code="INA")
        cls.person = Person.objects.create_user(username="intern-student", password="Test@123456", first_name="دانشجو", last_name="کارآموز", email="intern@example.com", national_id="9915000001", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.person, student_code="INA-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)

    def post_json(self, payload):
        return self.client.post(reverse("internship:create"), data=json.dumps(payload), content_type="application/json")

    def test_anonymous_access_is_rejected(self):
        self.assertEqual(self.client.get(reverse("internship:list")).status_code, 401)

    def test_student_affairs_management_queue_is_role_scoped(self):
        item = Internship.objects.create(
            student=self.student,
            request_type=self.kind,
            company_name="شرکت صف آزمایشی",
            intern_start_date=date.today() + timedelta(days=5),
            duration_hours=120,
            status=self.status,
        )
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("internship:management-queue")).status_code, 403)

        affairs_role = Role.objects.create(role_name="student_affairs_officer")
        affairs_account = UserAccount.objects.create(
            person=self.person, role=affairs_role, username="intern-affairs-account", password="unused"
        )
        session = self.client.session
        session["user_account_id"] = affairs_account.pk
        session.save()
        response = self.client.get(reverse("internship:management-queue"))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["internships"][0]["id"], item.pk)
        self.assertEqual(response.json()["internships"][0]["student_code"], self.student.student_code)

        education_role = Role.objects.create(role_name="education_officer")
        education_account = UserAccount.objects.create(
            person=self.person, role=education_role, username="intern-education-account", password="unused"
        )
        session = self.client.session
        session["user_account_id"] = education_account.pk
        session.save()
        self.assertEqual(self.client.get(reverse("internship:management-queue")).status_code, 403)

    def test_student_can_create_and_list_own_internship(self):
        self.client.force_login(self.person)
        response = self.post_json({"request_type": "internship_letter", "company_name": "شرکت آزمایشی", "start_date": (date.today() + timedelta(days=10)).isoformat(), "duration_hours": 120})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Internship.objects.get().student, self.student)
        self.assertEqual(len(self.client.get(reverse("internship:list")).json()["internships"]), 1)

    def test_invalid_duration_is_rejected(self):
        self.client.force_login(self.person)
        response = self.post_json({"request_type": "internship_letter", "company_name": "شرکت", "start_date": (date.today() + timedelta(days=10)).isoformat(), "duration_hours": 0})
        self.assertEqual(response.status_code, 400)


    def test_student_can_read_own_legacy_internship_request(self):
        legacy = InternshipRequest.objects.create(student=self.student, organization_name="سازمان قدیمی", start_date=date.today(), status=self.status)
        self.client.force_login(self.person)
        listing = self.client.get(reverse("internship:legacy-requests"))
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["count"], 1)
        self.assertTrue(listing.json()["read_only"])
        detail = self.client.get(reverse("internship:legacy-request-detail", args=[legacy.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["legacy_request"]["organization_name"], "سازمان قدیمی")

    def test_student_cannot_read_another_students_legacy_internship_request(self):
        other = Person.objects.create_user(username="intern-other", password="Test@123456", first_name="دیگر", last_name="دانشجو", email="intern-other@example.com", national_id="9915000002", birth_date=date(2001, 1, 1), birth_place="تهران")
        legacy = InternshipRequest.objects.create(student=self.student, organization_name="سازمان", start_date=date.today(), status=self.status)
        self.client.force_login(other)
        response = self.client.get(reverse("internship:legacy-request-detail", args=[legacy.pk]))
        self.assertEqual(response.status_code, 404)

    def test_creation_rejects_client_supplied_owner_status_and_review_fields(self):
        self.client.force_login(self.person)
        response = self.post_json({
            "request_type": "internship_letter", "company_name": "شرکت",
            "start_date": (date.today() + timedelta(days=10)).isoformat(), "duration_hours": 120,
            "student_id": 9999, "status": self.status.pk, "reviewed_by": 1,
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Internship.objects.count(), 0)


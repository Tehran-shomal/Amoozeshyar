from datetime import date
from django.test import TestCase
from django.urls import reverse
from apps.core.models import Constant, Department, Faculty, Field, Person, Student


class StudentReportsAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        faculty = Faculty.objects.create(faculty_name="دانشکده گزارش", faculty_code="RPA")
        department = Department.objects.create(faculty=faculty, department_name="گروه گزارش", department_code="RPA")
        field = Field.objects.create(department=department, field_name="رشته گزارش", field_code="RPA")
        cls.person = Person.objects.create_user(username="report-student", password="Test@123456", first_name="دانشجو", last_name="گزارش", email="report@example.com", national_id="9917000001", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.person, student_code="RPA-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)

    def test_anonymous_access_is_rejected(self):
        self.assertEqual(self.client.get(reverse("reports:academic-summary")).status_code, 401)

    def test_student_receives_own_academic_summary(self):
        self.client.force_login(self.person)
        response = self.client.get(reverse("reports:academic-summary"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["summary"]["student_code"], "RPA-001")
        self.assertEqual(response.json()["summary"]["enrollments"], 0)

    def test_student_can_export_own_summary_as_utf8_csv(self):
        self.client.force_login(self.person)
        response = self.client.get(reverse("reports:academic-summary-csv"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn("کد دانشجویی".encode(), response.content)
        self.assertIn(b"RPA-001", response.content)

    def test_anonymous_csv_export_is_rejected(self):
        self.assertEqual(self.client.get(reverse("reports:academic-summary-csv")).status_code, 401)

    def test_csv_export_neutralizes_formula_like_student_code(self):
        self.student.student_code = '=HYPERLINK("https://example.invalid")'
        self.student.save(update_fields=["student_code"])
        self.client.force_login(self.person)
        response = self.client.get(reverse("reports:academic-summary-csv"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"'=HYPERLINK(", response.content)
        self.assertNotIn(b'filename="academic-summary-=HYPERLINK', response["Content-Disposition"].encode())

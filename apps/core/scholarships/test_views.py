import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Constant, Department, Faculty, Field, Person, Role, ScholarshipApplication, Student, UserAccount


class StudentApplicationAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.review = Constant.objects.create(category="review_status", code="pending", label="در انتظار بررسی")
        faculty = Faculty.objects.create(faculty_name="دانشکده بورسیه", faculty_code="SFA")
        department = Department.objects.create(faculty=faculty, department_name="گروه بورسیه", department_code="SFA")
        field = Field.objects.create(department=department, field_name="رشته بورسیه", field_code="SFA")
        cls.person = Person.objects.create_user(username="scholarship-student", password="Test@123456", first_name="دانشجو", last_name="اول", email="scholarship@example.com", national_id="9912000001", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.person, student_code="SFA-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)
        cls.other_person = Person.objects.create_user(username="scholarship-other", password="Test@123456", first_name="دانشجو", last_name="دوم", email="scholarship2@example.com", national_id="9912000002", birth_date=date(2000, 2, 1), birth_place="تهران")
        cls.other_student = Student.objects.create(person=cls.other_person, student_code="SFA-002", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_anonymous_access_is_rejected(self):
        self.assertEqual(self.client.get(reverse("scholarships:list")).status_code, 401)

    def test_scholarship_reviewer_queue_requires_exact_active_role_account(self):
        item = ScholarshipApplication.objects.create(
            scholarship_applicant=self.other_student,
            scholarship_type="need",
            scholarship_reason="نیاز مالی",
            scholarship_status=self.review,
        )
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("scholarships:management-queue")).status_code, 403)

        reviewer_role = Role.objects.create(role_name="scholarship_officer")
        reviewer_account = UserAccount.objects.create(
            person=self.person, role=reviewer_role, username="scholarship-reviewer-account", password="unused"
        )
        session = self.client.session
        session["user_account_id"] = reviewer_account.pk
        session.save()
        response = self.client.get(reverse("scholarships:management-queue"))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["applications"][0]["id"], item.pk)
        self.assertEqual(response.json()["applications"][0]["student_code"], self.other_student.student_code)

        education_role = Role.objects.create(role_name="education_officer")
        education_account = UserAccount.objects.create(
            person=self.person, role=education_role, username="scholarship-education-account", password="unused"
        )
        session = self.client.session
        session["user_account_id"] = education_account.pk
        session.save()
        self.assertEqual(self.client.get(reverse("scholarships:management-queue")).status_code, 403)

    def test_student_can_create_and_list_own_application(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("scholarships:create"), {"scholarship_type": "merit", "reason": "معدل تحصیلی مناسب"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["application"]["status"]["code"], "pending")
        listed = self.client.get(reverse("scholarships:list"))
        self.assertEqual(len(listed.json()["applications"]), 1)

    def test_student_cannot_read_another_students_application(self):
        from apps.core.models import ScholarshipApplication
        item = ScholarshipApplication.objects.create(scholarship_applicant=self.other_student, scholarship_type="need", scholarship_reason="private", scholarship_status=self.review)
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("scholarships:detail", args=[item.pk])).status_code, 404)

    def test_invalid_application_is_rejected(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("scholarships:create"), {"scholarship_type": "", "reason": ""})
        self.assertEqual(response.status_code, 400)

    def test_creation_rejects_client_supplied_owner_and_status(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("scholarships:create"), {
            "scholarship_type": "merit", "reason": "معدل مناسب",
            "scholarship_applicant": self.other_student.pk, "scholarship_status": self.review.pk,
        })
        self.assertEqual(response.status_code, 400)


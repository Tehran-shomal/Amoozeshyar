import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import Constant, Department, Faculty, Field, Person, Student, StudentServiceRequest, Role, UserAccount


class StudentServicesAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        status = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.kind = Constant.objects.create(category="service_request_type", code="certificate", label="گواهی")
        cls.submitted = Constant.objects.get_or_create(category="review_status", code="submitted", defaults={"label": "ثبت‌شده"})[0]
        cls.in_review = Constant.objects.get_or_create(category="review_status", code="in_review", defaults={"label": "در حال بررسی"})[0]
        cls.approved = Constant.objects.get_or_create(category="review_status", code="approved", defaults={"label": "تأیید"})[0]
        faculty = Faculty.objects.create(faculty_name="دانشکده API", faculty_code="SSA")
        department = Department.objects.create(faculty=faculty, department_name="گروه API", department_code="SSA")
        field = Field.objects.create(department=department, field_name="رشته API", field_code="SSA")

        cls.person = Person.objects.create_user(
            username="services-student", password="Test@Password123", first_name="دانشجو",
            last_name="آزمایشی", email="services-student@example.com", national_id="0081234501",
            birth_date=date(2000, 1, 1), birth_place="تهران",
        )
        cls.student = Student.objects.create(
            person=cls.person, student_code="SSA-001", educational_level=level,
            field=field, application_date=date(2022, 9, 23), status=status,
        )
        cls.other_person = Person.objects.create_user(
            username="other-services-student", password="Test@Password123", first_name="دانشجوی",
            last_name="دیگر", email="other-services-student@example.com", national_id="0081234502",
            birth_date=date(2000, 2, 2), birth_place="اصفهان",
        )
        cls.other_student = Student.objects.create(
            person=cls.other_person, student_code="SSA-002", educational_level=level,
            field=field, application_date=date(2022, 9, 23), status=status,
        )

    def test_anonymous_user_is_denied(self):
        response = self.client.get(reverse("student_services:list"))
        self.assertEqual(response.status_code, 401)

    def test_student_can_list_active_service_types(self):
        self.client.force_login(self.person)
        response = self.client.get(reverse("student_services:types"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["service_types"], [{"code": "certificate", "label": "گواهی"}])

    def test_student_can_create_and_list_own_request(self):
        self.client.force_login(self.person)
        response = self.client.post(
            reverse("student_services:create"),
            data=json.dumps({"type_code": "certificate", "data": "گواهی اشتغال به تحصیل"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        request_id = response.json()["request"]["id"]
        self.assertEqual(response.json()["request"]["student_code"], "SSA-001")
        self.assertEqual(response.json()["request"]["status"]["code"], "submitted")
        self.assertTrue(StudentServiceRequest.objects.filter(pk=request_id, service_requester=self.student, service_decision_state=self.submitted).exists())

        listed = self.client.get(reverse("student_services:list"))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([x["id"] for x in listed.json()["requests"]], [request_id])

    def test_student_cannot_read_another_students_request(self):
        item = StudentServiceRequest.objects.create(
            service_requester=self.other_student, service_request_kind=self.kind,
            service_request_data="اطلاعات خصوصی",
        )
        self.client.force_login(self.person)
        response = self.client.get(reverse("student_services:detail", args=[item.pk]))
        self.assertEqual(response.status_code, 404)

    def test_invalid_type_is_rejected_as_json(self):
        self.client.force_login(self.person)
        response = self.client.post(
            reverse("student_services:create"),
            data=json.dumps({"type_code": "not-real", "data": "درخواست"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_type")

    def test_oversized_request_data_is_rejected(self):
        self.client.force_login(self.person)
        response = self.client.post(
            reverse("student_services:create"),
            data=json.dumps({"type_code": "certificate", "data": "x" * 5001}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_data")
    def test_create_rejects_client_supplied_owner_or_decision_fields(self):
        self.client.force_login(self.person)
        response = self.client.post(
            reverse("student_services:create"),
            data=json.dumps({"type_code": "certificate", "data": "درخواست", "service_requester": self.other_student.pk, "service_decision_state": "approved"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StudentServiceRequest.objects.filter(service_requester=self.student).exists())


    def test_management_queue_requires_education_officer_or_admin(self):
        item = StudentServiceRequest.objects.create(service_requester=self.student, service_request_kind=self.kind, service_request_data="درخواست مدیریتی")
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("student_services:management-list")).status_code, 403)
        reviewer_person = Person.objects.create_user(username="service-officer", password="Test@123456", first_name="کارشناس", last_name="آموزش", email="service-officer@example.com", national_id="0081234599", birth_date=date(1980, 1, 1), birth_place="تهران")
        role, _ = Role.objects.get_or_create(role_name="education_officer")
        account = UserAccount.objects.create(person=reviewer_person, role=role, username="service-officer-account", password="unused")
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        self.client.force_login(reviewer_person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = account.pk
        session.save()
        response = self.client.get(reverse("student_services:management-list"))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row["id"] for row in response.json()["requests"]], [item.pk])

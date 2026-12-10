import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import (
    Constant, CreditTransferRequest, Department, Faculty, Field, Person,
    Student, TransferRequest, Role, UserAccount,
)


class StudentAcademicRequestsAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.pending = Constant.objects.create(category="review_status", code="pending", label="در انتظار بررسی")
        faculty = Faculty.objects.create(faculty_name="دانشکده درخواست API", faculty_code="ARQ")
        department = Department.objects.create(faculty=faculty, department_name="گروه درخواست API", department_code="ARQ")
        field = Field.objects.create(department=department, field_name="رشته درخواست API", field_code="ARQ")
        cls.person = Person.objects.create_user(
            username="academic-request-student", password="Test@Password123",
            first_name="دانشجو", last_name="درخواست", email="academic-request@example.com",
            national_id="0091234501", birth_date=date(2000, 1, 1), birth_place="تهران",
        )
        cls.student = Student.objects.create(
            person=cls.person, student_code="ARQ-001", educational_level=level,
            field=field, application_date=date(2022, 9, 23), status=active,
        )
        cls.other_person = Person.objects.create_user(
            username="academic-request-other", password="Test@Password123",
            first_name="دانشجوی", last_name="دیگر", email="academic-other@example.com",
            national_id="0091234502", birth_date=date(2000, 2, 2), birth_place="اصفهان",
        )
        cls.other_student = Student.objects.create(
            person=cls.other_person, student_code="ARQ-002", educational_level=level,
            field=field, application_date=date(2022, 9, 23), status=active,
        )

    def _post(self, route, payload):
        return self.client.post(reverse(route), data=json.dumps(payload), content_type="application/json")

    def test_anonymous_access_is_denied_for_both_request_types(self):
        self.assertEqual(self.client.get(reverse("requests:transfers")).status_code, 401)
        self.assertEqual(self.client.get(reverse("requests:credit-transfers")).status_code, 401)

    def test_student_can_create_and_list_transfer_request(self):
        self.client.force_login(self.person)
        response = self._post("requests:transfers", {
            "destination_university": "دانشگاه مقصد",
        })
        self.assertEqual(response.status_code, 201)
        item = TransferRequest.objects.get(pk=response.json()["request"]["id"])
        self.assertEqual(item.student, self.student)
        self.assertEqual(item.review_status, self.pending)
        listed = self.client.get(reverse("requests:transfers"))
        self.assertEqual([x["id"] for x in listed.json()["requests"]], [item.pk])

    def test_student_cannot_read_another_students_transfer_request(self):
        item = TransferRequest.objects.create(
            student=self.other_student, destination_university="دانشگاه دیگر", review_status=self.pending,
        )
        self.client.force_login(self.person)
        response = self.client.get(reverse("requests:transfer-detail", args=[item.pk]))
        self.assertEqual(response.status_code, 404)

    def test_transfer_request_rejects_missing_or_oversized_destination(self):
        self.client.force_login(self.person)
        self.assertEqual(self._post("requests:transfers", {}).status_code, 400)
        self.assertEqual(self._post("requests:transfers", {"destination_university": "x" * 256}).status_code, 400)

    def test_student_can_create_and_list_credit_transfer_request(self):
        self.client.force_login(self.person)
        response = self._post("requests:credit-transfers", {
            "source_university": "دانشگاه مبدأ",
        })
        self.assertEqual(response.status_code, 201)
        item = CreditTransferRequest.objects.get(pk=response.json()["request"]["id"])
        self.assertEqual(item.student, self.student)
        self.assertEqual(item.status, self.pending)
        listed = self.client.get(reverse("requests:credit-transfers"))
        self.assertEqual([x["id"] for x in listed.json()["requests"]], [item.pk])

    def test_student_cannot_read_another_students_credit_transfer_request(self):
        item = CreditTransferRequest.objects.create(student=self.other_student, source_university="مبدأ", status=self.pending)
        self.client.force_login(self.person)
        response = self.client.get(reverse("requests:credit-transfer-detail", args=[item.pk]))
        self.assertEqual(response.status_code, 404)

    def test_credit_transfer_request_rejects_invalid_source(self):
        self.client.force_login(self.person)
        self.assertEqual(self._post("requests:credit-transfers", {"source_university": " "}).status_code, 400)
        self.assertEqual(self._post("requests:credit-transfers", {"source_university": "x" * 256}).status_code, 400)

    def test_missing_initial_status_returns_configuration_error(self):
        self.client.force_login(self.person)
        Constant.objects.filter(pk=self.pending.pk).update(is_active=False)
        response = self._post("requests:transfers", {"destination_university": "دانشگاه مقصد"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "request_status_unavailable")
    def test_transfer_creation_rejects_client_supplied_owner_or_unknown_fields(self):
        self.client.force_login(self.person)
        response = self._post("requests:transfers", {
            "destination_university": "دانشگاه مقصد", "student_id": self.other_student.pk,
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TransferRequest.objects.filter(student=self.student).exists())

    def test_credit_transfer_creation_rejects_client_supplied_owner_or_unknown_fields(self):
        self.client.force_login(self.person)
        response = self._post("requests:credit-transfers", {
            "source_university": "دانشگاه مبدأ", "status": "approved",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(CreditTransferRequest.objects.filter(student=self.student).exists())


    def test_management_transfer_queues_are_role_protected_and_scoped(self):
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        transfer = TransferRequest.objects.create(student=self.student, destination_university="مقصد", review_status=self.pending)
        credit = CreditTransferRequest.objects.create(student=self.student, source_university="مبدأ", status=self.pending)
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("requests:management-transfers")).status_code, 403)
        reviewer_person = Person.objects.create_user(username="request-admin", password="Test@123456", first_name="مدیر", last_name="سامانه", email="request-admin@example.com", national_id="0091234599", birth_date=date(1980, 1, 1), birth_place="تهران")
        role, _ = Role.objects.get_or_create(role_name="admin")
        account = UserAccount.objects.create(person=reviewer_person, role=role, username="request-admin-account", password="unused")
        self.client.force_login(reviewer_person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = account.pk
        session.save()
        transfer_response = self.client.get(reverse("requests:management-transfers"))
        credit_response = self.client.get(reverse("requests:management-credit-transfers"))
        self.assertEqual(transfer_response.status_code, 200, transfer_response.content)
        self.assertEqual(credit_response.status_code, 200, credit_response.content)
        self.assertEqual([row["id"] for row in transfer_response.json()["requests"]], [transfer.pk])
        self.assertEqual([row["id"] for row in credit_response.json()["requests"]], [credit.pk])

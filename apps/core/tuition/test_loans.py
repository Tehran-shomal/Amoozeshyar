import json
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
from apps.core.models import Department, Faculty, Field, Installment, LoanRequest, Person, Role, Student, UserAccount


class LoanRequestAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        faculty = Faculty.objects.create(faculty_name="دانشکده تسهیلات", faculty_code="LOAN")
        department = Department.objects.create(faculty=faculty, department_name="گروه تسهیلات", department_code="LOAN")
        field = Field.objects.create(department=department, field_name="رشته تسهیلات", field_code="LOAN")
        cls.student_person = Person.objects.create_user(
            username="loan-student", password="Test@Password123", first_name="دانشجو", last_name="وام",
            email="loan-student@example.com", national_id="0071234501", birth_date=date(2000, 1, 1), birth_place="تهران",
        )
        cls.student = Student.objects.create(person=cls.student_person, student_code="LOAN-001", field=field, application_date=date(2022, 9, 23))
        cls.other_person = Person.objects.create_user(
            username="loan-other", password="Test@Password123", first_name="دانشجوی", last_name="دیگر",
            email="loan-other@example.com", national_id="0071234502", birth_date=date(2000, 2, 2), birth_place="اصفهان",
        )
        cls.other_student = Student.objects.create(person=cls.other_person, student_code="LOAN-002", field=field, application_date=date(2022, 9, 23))
        affairs_role = Role.objects.create(role_name="student_affairs_officer")
        finance_role = Role.objects.create(role_name="finance_officer")
        cls.affairs_person = Person.objects.create_user(
            username="loan-affairs", password="Test@Password123", first_name="کارشناس", last_name="دانشجویی",
            email="loan-affairs@example.com", national_id="0071234503", birth_date=date(1980, 1, 1), birth_place="تهران",
        )
        cls.finance_person = Person.objects.create_user(
            username="loan-finance", password="Test@Password123", first_name="کارشناس", last_name="مالی",
            email="loan-finance@example.com", national_id="0071234504", birth_date=date(1980, 1, 2), birth_place="تهران",
        )
        cls.affairs_account = UserAccount.objects.create(person=cls.affairs_person, role=affairs_role, username="loan-affairs-account", password="unused")
        cls.finance_account = UserAccount.objects.create(person=cls.finance_person, role=finance_role, username="loan-finance-account", password="unused")

    def _post(self, route, payload, args=None):
        return self.client.post(reverse(route, args=args), data=json.dumps(payload), content_type="application/json")

    def _login_account(self, account):
        self.client.force_login(account.person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = account.pk
        session.save()

    def _loan(self, status=LoanRequest.Status.PENDING_STUDENT_AFFAIRS):
        return LoanRequest.objects.create(student=self.student, amount=Decimal("1000.00"), installment_count=2, reason="نیاز مالی", status=status)

    def test_student_can_create_and_list_own_loan(self):
        self.client.force_login(self.student_person)
        response = self._post("tuition:loans", {"amount": "1000.00", "installment_count": 2, "reason": "نیاز مالی", "student_id": self.other_student.pk})
        self.assertEqual(response.status_code, 201)
        loan = LoanRequest.objects.get(pk=response.json()["loan"]["id"])
        self.assertEqual(loan.student, self.student)
        self.assertEqual(loan.status, LoanRequest.Status.PENDING_STUDENT_AFFAIRS)
        self.assertEqual(len(self.client.get(reverse("tuition:loans")).json()["loans"]), 1)

    def test_student_cannot_read_another_students_loan(self):
        loan = LoanRequest.objects.create(student=self.other_student, amount=Decimal("1000"), installment_count=1)
        self.client.force_login(self.student_person)
        self.assertEqual(self.client.get(reverse("tuition:loan-detail", args=[loan.pk])).status_code, 404)

    def test_invalid_amount_and_installment_count_are_rejected(self):
        self.client.force_login(self.student_person)
        payloads = [
            {"amount": "0", "installment_count": 1},
            {"amount": "10.001", "installment_count": 1},
            {"amount": "100", "installment_count": 0},
            {"amount": "100", "installment_count": True},
        ]
        for payload in payloads:
            self.assertEqual(self._post("tuition:loans", payload).status_code, 400)

    def test_student_affairs_approval_moves_request_to_finance(self):
        loan = self._loan()
        self._login_account(self.affairs_account)
        response = self._post("tuition:loan-review", {"decision": "approved", "note": "تأیید اولیه"}, [loan.pk])
        self.assertEqual(response.status_code, 200)
        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanRequest.Status.PENDING_FINANCE)
        self.assertEqual(loan.student_affairs_reviewer, self.affairs_account)
        self.assertEqual(loan.installments.count(), 0)

    def test_finance_cannot_skip_student_affairs_and_affairs_cannot_review_finance_stage(self):
        loan = self._loan()
        self._login_account(self.finance_account)
        self.assertEqual(self._post("tuition:loan-review", {"decision": "approved", "installments": []}, [loan.pk]).status_code, 403)
        loan.status = LoanRequest.Status.PENDING_FINANCE
        loan.save(update_fields=["status"])
        self._login_account(self.affairs_account)
        self.assertEqual(self._post("tuition:loan-review", {"decision": "approved"}, [loan.pk]).status_code, 403)

    def test_finance_approval_creates_schedule_with_exact_total(self):
        loan = self._loan(LoanRequest.Status.PENDING_FINANCE)
        self._login_account(self.finance_account)
        response = self._post("tuition:loan-review", {"decision": "approved", "installments": [
            {"due_date": "2027-01-01", "amount": "400.00"},
            {"due_date": "2027-02-01", "amount": "600.00"},
        ]}, [loan.pk])
        self.assertEqual(response.status_code, 200)
        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanRequest.Status.APPROVED)
        self.assertEqual(loan.installments.count(), 2)
        self.assertEqual(sum(loan.installments.values_list("amount", flat=True)), Decimal("1000.00"))
        self.assertEqual(loan.finance_reviewer, self.finance_account)

    def test_invalid_schedule_is_atomic_and_does_not_finalize(self):
        loan = self._loan(LoanRequest.Status.PENDING_FINANCE)
        self._login_account(self.finance_account)
        response = self._post("tuition:loan-review", {"decision": "approved", "installments": [
            {"due_date": "2027-02-01", "amount": "400.00"},
            {"due_date": "2027-01-01", "amount": "500.00"},
        ]}, [loan.pk])
        self.assertEqual(response.status_code, 400)
        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanRequest.Status.PENDING_FINANCE)
        self.assertEqual(Installment.objects.filter(loan_request=loan).count(), 0)

    def test_rejected_loan_cannot_be_reviewed_again(self):
        loan = self._loan()
        self._login_account(self.affairs_account)
        response = self._post("tuition:loan-review", {"decision": "rejected", "note": "عدم احراز شرایط"}, [loan.pk])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["loan"]["status"], LoanRequest.Status.REJECTED)
        self.assertEqual(self._post("tuition:loan-review", {"decision": "approved"}, [loan.pk]).status_code, 409)

    def test_review_queues_are_separated_by_reviewer_role(self):
        affairs_loan = self._loan()
        finance_loan = self._loan(LoanRequest.Status.PENDING_FINANCE)
        self._login_account(self.affairs_account)
        response = self.client.get(reverse("tuition:loan-review-queue"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()["loans"]], [affairs_loan.pk])
        self._login_account(self.finance_account)
        response = self.client.get(reverse("tuition:loan-review-queue"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()["loans"]], [finance_loan.pk])

    def test_same_person_cannot_approve_both_stages_even_with_two_roles(self):
        dual_role = Role.objects.create(role_name="finance_officer")
        dual_account = UserAccount.objects.create(
            person=self.affairs_person, role=dual_role,
            username="loan-affairs-finance-account", password="unused",
        )
        loan = self._loan(LoanRequest.Status.PENDING_FINANCE)
        loan.student_affairs_reviewer = self.affairs_account
        loan.student_affairs_reviewed_at = timezone.now()
        loan.save(update_fields=["student_affairs_reviewer", "student_affairs_reviewed_at"])
        self._login_account(dual_account)
        response = self._post("tuition:loan-review", {
            "decision": "approved",
            "installments": [
                {"due_date": "2027-01-01", "amount": "1000.00"},
                {"due_date": "2027-02-01", "amount": "0.00"},
            ],
        }, [loan.pk])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "separation_of_duties")

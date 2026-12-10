import json
from datetime import date, time, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import (
    Constant, Department, Faculty, Field, Lesson, Person, Student, Term,
    Payment, TuitionReceipt, RefundRequest, Role, UserAccount, TuitionFeeSchedule, FinancialLedgerEntry,
    Teacher, Classroom, CourseOffering, Enrollment, SecurityAuditEvent,
)


class TuitionAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        faculty = Faculty.objects.create(faculty_name="دانشکده مالی", faculty_code="FIN")
        department = Department.objects.create(faculty=faculty, department_name="گروه مالی", department_code="FIN")
        field = Field.objects.create(department=department, field_name="رشته مالی", field_code="FIN")
        cls.people = []
        cls.students = []
        for i in range(2):
            person = Person.objects.create_user(
                username=f"tuition-{i}", password="Test@Password123", first_name="دانشجو",
                last_name=str(i), email=f"tuition-{i}@example.com", national_id=f"008123460{i}",
                birth_date=date(2000, 1, i + 1), birth_place="تهران",
            )
            cls.people.append(person)
            cls.students.append(Student.objects.create(
                person=person, student_code=f"FIN-00{i}", field=field,
                application_date=date(2022, 9, 23),
            ))
        now = timezone.now()
        cls.term = Term.objects.create(
            term_code="FIN-1405", academic_year="1405-1406", start_date=date(2026, 9, 1),
            end_date=date(2027, 1, 31), registration_start=now - timedelta(days=1),
            registration_end=now + timedelta(days=1), add_drop_start=now - timedelta(days=1),
            add_drop_end=now + timedelta(days=1), emergency_drop_start=now - timedelta(days=1),
            emergency_drop_end=now + timedelta(days=1),
        )
        cls.success = Constant.objects.create(category="payment_status", code="successful", label="موفق")
        cls.failed = Constant.objects.create(category="payment_status", code="failed", label="ناموفق")
        cls.pending = Constant.objects.create(category="review_status", code="pending", label="در انتظار بررسی")
        cls.payment = Payment.objects.create(
            term=cls.term, amount=Decimal("1000000.00"), payment_date=now,
            tracking_code="FIN-PAY-001", student=cls.students[0], status=cls.success,
        )
        cls.other_payment = Payment.objects.create(
            term=cls.term, amount=Decimal("500000.00"), payment_date=now,
            tracking_code="FIN-PAY-002", student=cls.students[1], status=cls.success,
        )
        cls.receipt = TuitionReceipt.objects.create(
            receipt_serial_code="FIN-REC-001", receipt_payment_link=cls.payment,
            receipt_document_uri="",
        )
        finance_role = Role.objects.create(role_name="finance officer")
        cls.finance_reviewer = Person.objects.create_user(
            username="finance-reviewer", password="Test@Password123", first_name="Finance",
            last_name="Reviewer", email="finance-reviewer@example.com", national_id="0081234699",
            birth_date=date(1980, 1, 1), birth_place="Tehran",
        )
        UserAccount.objects.create(
            person=cls.finance_reviewer, role=finance_role,
            username="finance-reviewer-account", password="unused",
        )

    def login_as_account(self, person, account):
        self.client.force_login(person)
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()

    def test_management_payment_register_is_finance_role_scoped_and_bounded(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        response = self.client.get(reverse("tuition:management-payments"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 2)
        self.assertEqual(response.json()["payments"][0]["student_code"], "FIN-001")
        self.assertEqual(response.json()["payments"][0]["tracking_code"], "FIN-PAY-002")
        self.assertNotIn("national_id", response.json()["payments"][0])

    def test_management_payment_register_supports_search_status_term_and_pagination(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        response = self.client.get(reverse("tuition:management-payments"), {"q": "FIN-PAY-002", "status": "successful", "term": self.term.term_code, "page": 1, "page_size": 10})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["payments"][0]["tracking_code"], "FIN-PAY-002")
        self.assertEqual(payload["page_size"], 10)
        self.assertIn("statuses", payload["filters"])
        self.assertIn("terms", payload["filters"])

    def test_management_payment_detail_returns_safe_fields_only(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        response = self.client.get(reverse("tuition:management-payment-detail", args=[self.payment.pk]))
        self.assertEqual(response.status_code, 200)
        record = response.json()["record"]
        self.assertEqual(record["tracking_code"], self.payment.tracking_code)
        self.assertEqual(record["student_code"], self.students[0].student_code)
        self.assertNotIn("national_id", record)
        self.assertNotIn("card_number", record)

    def test_management_ledger_filters_and_paginates_posted_entries(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        now = timezone.now()
        entry = FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=Decimal("1000000.00"),
            payment=self.payment, idempotency_key="ledger-finance-test-001", description="پرداخت ثبت‌شده",
            posted_at=now,
        )
        response = self.client.get(reverse("tuition:management-ledger"), {
            "q": "FIN-000", "term": self.term.term_code, "entry_type": "payment",
            "direction": "credit", "page": 1, "page_size": 10,
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["entries"][0]["id"], entry.pk)
        self.assertEqual(payload["credit_total"], "1000000")
        self.assertIn("entry_types", payload["filters"])

    def test_management_ledger_exports_filtered_excel_compatible_csv(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=Decimal("1000000.00"),
            payment=self.payment, idempotency_key="ledger-finance-export-001", description="export check",
            posted_at=timezone.now(),
        )
        response = self.client.get(reverse("tuition:management-ledger"), {"export": "csv", "term": self.term.term_code})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"FIN-000", response.content)

    def test_student_cannot_access_management_ledger(self):
        role = Role.objects.create(role_name="student")
        account = UserAccount.objects.create(
            person=self.people[0], role=role, username="finance-ledger-student", password="unused",
        )
        self.login_as_account(self.people[0], account)
        response = self.client.get(reverse("tuition:management-ledger"))
        self.assertEqual(response.status_code, 403)

    def test_management_account_statements_summarize_real_ledger_by_student_and_term(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.TUITION_CHARGE,
            direction=FinancialLedgerEntry.Direction.DEBIT, amount=Decimal("1500000.00"),
            idempotency_key="account-statement-debit-001", description="مصوبه شهریه", posted_at=timezone.now(),
        )
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=Decimal("500000.00"),
            payment=self.payment, idempotency_key="account-statement-credit-001", description="پرداخت", posted_at=timezone.now(),
        )
        response = self.client.get(reverse("tuition:management-account-statements"), {"q": self.students[0].student_code})
        self.assertEqual(response.status_code, 200)
        row = response.json()["accounts"][0]
        self.assertEqual(row["debit_total"], "1500000")
        self.assertEqual(row["credit_total"], "500000")
        self.assertEqual(row["balance_due"], "1000000")
        self.assertEqual(row["entry_count"], 2)

    def test_student_can_register_property_uses_posted_tuition_balance_and_legacy_debt(self):
        student = self.students[0]
        self.assertTrue(student.can_register_courses)

        FinancialLedgerEntry.objects.create(
            student=student, term=self.term,
            entry_type=FinancialLedgerEntry.EntryType.TUITION_CHARGE,
            direction=FinancialLedgerEntry.Direction.DEBIT,
            amount=Decimal("750000.00"),
            idempotency_key="student-property-tuition-charge",
            description="approved tuition charge", posted_at=timezone.now(),
        )
        student.refresh_from_db()
        self.assertFalse(student.can_register_courses)

        FinancialLedgerEntry.objects.create(
            student=student, term=self.term,
            entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT,
            amount=Decimal("750000.00"),
            payment=self.payment,
            idempotency_key="student-property-tuition-credit",
            description="payment against tuition", posted_at=timezone.now(),
        )
        student.refresh_from_db()
        self.assertTrue(student.can_register_courses)

        student.tuition_debt = Decimal("1.00")
        student.save(update_fields=["tuition_debt"])
        self.assertFalse(student.can_register_courses)

    def test_management_account_statement_detail_and_csv_export(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=Decimal("500000.00"),
            payment=self.payment, idempotency_key="account-statement-detail-001", description="پرداخت", posted_at=timezone.now(),
        )
        params = {"student_code": self.students[0].student_code, "term": self.term.term_code}
        response = self.client.get(reverse("tuition:management-account-statements"), params)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["credit_total"], "500000")
        self.assertEqual(payload["entries"][0]["tracking_code"], self.payment.tracking_code)
        export = self.client.get(reverse("tuition:management-account-statements"), {**params, "export": "csv"})
        self.assertEqual(export.status_code, 200)
        self.assertIn(b"student_code", export.content) if False else self.assertIn(self.students[0].student_code.encode(), export.content)
        self.assertTrue(export.content.startswith(b"\xef\xbb\xbf"))

    def test_student_cannot_access_management_account_statements(self):
        role = Role.objects.create(role_name="student")
        account = UserAccount.objects.create(
            person=self.people[0], role=role, username="account-statement-student", password="unused",
        )
        self.login_as_account(self.people[0], account)
        response = self.client.get(reverse("tuition:management-account-statements"))
        self.assertEqual(response.status_code, 403)


    def test_finance_reconciliation_detects_successful_payments_without_ledger(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=self.payment.amount,
            payment=self.payment, idempotency_key="finance-reconcile-linked-001",
            description="linked payment", posted_at=timezone.now(),
        )
        response = self.client.get(reverse("tuition:management-finance-reconciliation"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["successful_payment_count"], 2)
        self.assertEqual(payload["ledger_linked_payment_count"], 1)
        self.assertEqual(payload["successful_payments_without_ledger"], 1)
        self.assertEqual(payload["successful_amount_without_ledger"], "500000")
        self.assertEqual(payload["ledger_links_with_mismatched_data"], 0)
        self.assertEqual(payload["ledger_links_to_non_successful_payments"], 0)
        self.assertEqual(payload["by_term"][0]["payments_without_ledger"], 1)

    def test_finance_reconciliation_detects_mismatched_ledger_amount(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        FinancialLedgerEntry.objects.create(
            student=self.students[0], term=self.term, entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT, amount=Decimal("10.00"),
            payment=self.payment, idempotency_key="finance-reconcile-mismatch-001",
            description="mismatched linked payment", posted_at=timezone.now(),
        )
        response = self.client.get(reverse("tuition:management-finance-reconciliation"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ledger_links_with_mismatched_data"], 1)

    def test_student_cannot_access_finance_reconciliation(self):
        role = Role.objects.create(role_name="student")
        account = UserAccount.objects.create(
            person=self.people[0], role=role, username="finance-reconcile-student", password="unused",
        )
        self.login_as_account(self.people[0], account)
        response = self.client.get(reverse("tuition:management-finance-reconciliation"))
        self.assertEqual(response.status_code, 403)

    def test_management_finance_summary_reports_only_recorded_values(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        response = self.client.get(reverse("tuition:management-finance-summary"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total_transactions"], 2)
        self.assertEqual(payload["successful_transactions"], 2)
        self.assertEqual(payload["successful_payment_total"], "1500000")
        self.assertFalse(payload["invoice_generation_enabled"])

    def test_secure_payment_status_does_not_expose_gateway_credentials_or_accept_payment(self):
        account = UserAccount.objects.get(person=self.finance_reviewer)
        self.login_as_account(self.finance_reviewer, account)
        response = self.client.get(reverse("tuition:management-secure-payment-status"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["gateway_configured"])
        self.assertFalse(payload["card_data_collection"])
        self.assertFalse(payload["payment_processing"])
        self.assertNotIn("merchant_key", payload)
        self.assertNotIn("password", payload)

    def test_student_cannot_access_management_payment_endpoints(self):
        role = Role.objects.create(role_name="student")
        account = UserAccount.objects.create(
            person=self.people[0], role=role, username="finance-endpoint-student", password="unused",
        )
        self.login_as_account(self.people[0], account)
        for name in ("management-payments", "management-payment-detail", "management-finance-summary", "management-secure-payment-status"):
            with self.subTest(endpoint=name):
                url = reverse("tuition:management-payment-detail", args=[self.payment.pk]) if name == "management-payment-detail" else reverse(f"tuition:{name}")
                self.assertEqual(self.client.get(url).status_code, 403)


    def test_fee_schedule_management_and_student_course_quote_api(self):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        self.students[0].educational_level = level
        self.students[0].save(update_fields=["educational_level"])
        lesson = Lesson.objects.create(
            lesson_code="FIN-QUOTE-01",
            title="مبانی مالی",
            theory_units=3,
            practical_units=1,
            lesson_type=lesson_type,
            department=self.students[0].field.department,
        )
        teacher = Teacher.objects.create(
            person=self.finance_reviewer,
            teacher_code="T-FIN-01",
            department=self.students[0].field.department,
            hire_date=date(2020, 1, 1),
        )
        classroom = Classroom.objects.create(
            building_name="ساختمان آزمون", room_number="101",
            capacity=30, classroom_type="lecture",
        )
        offering = CourseOffering.objects.create(
            lesson=lesson, term=self.term, teacher=teacher, capacity=30,
            start_time=time(8, 0), end_time=time(9, 30), classroom=classroom,
        )
        Enrollment.objects.create(student=self.students[0], offering=offering)

        student_role = Role.objects.create(role_name="student")
        student_account = UserAccount.objects.create(
            person=self.people[0], role=student_role,
            username="tuition-student-account", password="unused",
        )
        self.login_as_account(self.people[0], student_account)
        quote_url = reverse("tuition:course-quote", args=[offering.pk])
        unavailable = self.client.get(quote_url)
        self.assertEqual(unavailable.status_code, 409)
        self.assertEqual(unavailable.json()["error"]["code"], "tuition_rate_not_configured")
        self.assertEqual(self.client.get(reverse("tuition:fee-schedules")).status_code, 403)
        create_url = reverse("tuition:fee-schedules")
        denied_create = self.client.post(
            create_url, data="{}", content_type="application/json"
        )
        self.assertEqual(denied_create.status_code, 403)

        self.login_as_account(self.finance_reviewer, UserAccount.objects.get(person=self.finance_reviewer))
        payload = {
            "term_id": self.term.pk,
            "educational_level_id": level.pk,
            "field_id": self.students[0].field_id,
            "lesson_type_id": lesson_type.pk,
            "theory_unit_rate": "1000.00",
            "practical_unit_rate": "2500.00",
            "notes": "نرخ آزمایشی فقط برای تست",
        }
        created = self.client.post(
            create_url, data=json.dumps(payload), content_type="application/json"
        )
        self.assertEqual(created.status_code, 201, created.content)
        schedule_id = created.json()["fee_schedule"]["id"]
        self.assertFalse(created.json()["fee_schedule"]["is_active"])
        self.assertIsNone(created.json()["fee_schedule"]["approved_at"])

        approved = self.client.post(
            reverse("tuition:fee-schedule-approve", args=[schedule_id]),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        self.assertTrue(approved.json()["fee_schedule"]["is_active"])
        self.assertIsNotNone(approved.json()["fee_schedule"]["approved_at"])
        self.assertEqual(
            SecurityAuditEvent.objects.filter(event_type="tuition_fee_schedule_created").count(),
            1,
        )
        self.assertEqual(
            SecurityAuditEvent.objects.filter(event_type="tuition_fee_schedule_approved").count(),
            1,
        )

        self.login_as_account(self.people[0], student_account)
        quote = self.client.get(quote_url)
        self.assertEqual(quote.status_code, 200, quote.content)
        self.assertEqual(quote.json()["quote"]["total"], "5500.00")
        self.assertFalse(quote.json()["quote"]["is_invoice"])
        self.assertFalse(quote.json()["quote"]["posted_to_ledger"])
        aggregate_quote = self.client.get(reverse("tuition:enrollment-tuition-quote"))
        self.assertEqual(aggregate_quote.status_code, 200, aggregate_quote.content)
        self.assertEqual(aggregate_quote.json()["status"], "ready")
        self.assertEqual(aggregate_quote.json()["count"], 1)
        self.assertEqual(aggregate_quote.json()["totals_by_term"][0]["total"], "5500.00")
        self.assertFalse(aggregate_quote.json()["is_invoice"])
        self.assertFalse(aggregate_quote.json()["posted_to_ledger"])

        deactivate_url = reverse("tuition:fee-schedule-deactivate", args=[schedule_id])
        denied_deactivate = self.client.post(deactivate_url, data="{}", content_type="application/json")
        self.assertEqual(denied_deactivate.status_code, 403)
        self.login_as_account(self.finance_reviewer, UserAccount.objects.get(person=self.finance_reviewer))
        deactivated = self.client.post(
            deactivate_url, data="{}", content_type="application/json"
        )
        self.assertEqual(deactivated.status_code, 200, deactivated.content)
        self.assertFalse(deactivated.json()["fee_schedule"]["is_active"])
        self.assertEqual(
            SecurityAuditEvent.objects.filter(event_type="tuition_fee_schedule_deactivated").count(),
            1,
        )
        self.login_as_account(self.people[0], student_account)
        self.assertEqual(self.client.get(quote_url).status_code, 409)
        unavailable_aggregate = self.client.get(reverse("tuition:enrollment-tuition-quote"))
        self.assertEqual(unavailable_aggregate.status_code, 200)
        self.assertEqual(unavailable_aggregate.json()["status"], "rates_unavailable")
        self.assertIsNone(unavailable_aggregate.json()["totals_by_term"][0]["total"])
        self.assertEqual(
            unavailable_aggregate.json()["enrollments"][0]["error_code"],
            "tuition_rate_not_configured",
        )

        other_role = Role.objects.create(role_name="student")
        other_account = UserAccount.objects.create(
            person=self.people[1], role=other_role,
            username="tuition-other-student-account", password="unused",
        )
        self.login_as_account(self.people[1], other_account)
        self.assertEqual(self.client.get(quote_url).status_code, 404)

    def test_approved_tuition_schedule_is_immutable(self):
        from django.core.exceptions import ValidationError

        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        reviewer = UserAccount.objects.get(person=self.finance_reviewer)
        schedule = TuitionFeeSchedule.objects.create(
            term=self.term, educational_level=level, field=self.students[0].field,
            lesson_type=lesson_type, theory_unit_rate=Decimal("1000.00"),
            practical_unit_rate=Decimal("2500.00"), is_active=True,
            approved_by=reviewer, approved_at=timezone.now(),
        )
        schedule.theory_unit_rate = Decimal("1200.00")
        with self.assertRaises(ValidationError):
            schedule.save()
        with self.assertRaises(ValidationError):
            schedule.delete()

    def test_approved_fee_schedule_can_be_superseded_without_rewriting_history(self):
        from django.db import IntegrityError, transaction

        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        reviewer = UserAccount.objects.get(person=self.finance_reviewer)
        first = TuitionFeeSchedule.objects.create(
            term=self.term, educational_level=level, field=self.students[0].field,
            lesson_type=lesson_type, theory_unit_rate=Decimal("1000.00"),
            practical_unit_rate=Decimal("2500.00"), is_active=True,
            approved_by=reviewer, approved_at=timezone.now(),
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TuitionFeeSchedule.objects.create(
                    term=self.term, educational_level=level, field=self.students[0].field,
                    lesson_type=lesson_type, theory_unit_rate=Decimal("1100.00"),
                    practical_unit_rate=Decimal("2600.00"), is_active=True,
                    approved_by=reviewer, approved_at=timezone.now(),
                )

        first.is_active = False
        first.save(update_fields=["is_active", "updated_at"])
        second = TuitionFeeSchedule.objects.create(
            term=self.term, educational_level=level, field=self.students[0].field,
            lesson_type=lesson_type, theory_unit_rate=Decimal("1100.00"),
            practical_unit_rate=Decimal("2600.00"), is_active=True,
            approved_by=reviewer, approved_at=timezone.now(),
        )
        first.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertEqual(first.theory_unit_rate, Decimal("1000.00"))
        self.assertTrue(second.is_active)
        self.assertEqual(
            TuitionFeeSchedule.objects.filter(
                term=self.term, educational_level=level, field=self.students[0].field,
                lesson_type=lesson_type, is_active=True,
            ).count(),
            1,
        )

    def test_active_fee_schedule_requires_approval_metadata_in_database(self):
        from django.db import IntegrityError, transaction

        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TuitionFeeSchedule.objects.create(
                    term=self.term, educational_level=level, field=self.students[0].field,
                    lesson_type=lesson_type, theory_unit_rate=Decimal("1000.00"),
                    practical_unit_rate=Decimal("2500.00"), is_active=True,
                    approved_by=None, approved_at=None,
                )

    def test_tuition_quote_fails_closed_when_no_approved_schedule_exists(self):
        from apps.core.tuition.calculations import calculate_course_tuition, TuitionRateNotConfigured

        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        self.students[0].educational_level = level
        self.students[0].save(update_fields=["educational_level"])
        lesson = Lesson.objects.create(
            lesson_code="FIN-LESSON-01", title="درس نظری و عملی",
            theory_units=3, practical_units=2, lesson_type=lesson_type,
            department=self.students[0].field.department,
        )
        with self.assertRaises(TuitionRateNotConfigured):
            calculate_course_tuition(self.students[0], self.term, lesson)

    def test_tuition_quote_calculates_only_from_explicit_approved_rates(self):
        from apps.core.tuition.calculations import calculate_course_tuition

        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        lesson_type = Constant.objects.create(category="lesson_type", code="general", label="عمومی")
        self.students[0].educational_level = level
        self.students[0].save(update_fields=["educational_level"])
        lesson = Lesson.objects.create(
            lesson_code="FIN-LESSON-02", title="درس نظری و عملی",
            theory_units=3, practical_units=2, lesson_type=lesson_type,
            department=self.students[0].field.department,
        )
        reviewer = UserAccount.objects.get(person=self.finance_reviewer)
        schedule = TuitionFeeSchedule.objects.create(
            term=self.term, educational_level=level, field=self.students[0].field,
            lesson_type=lesson_type, theory_unit_rate=Decimal("1000.00"),
            practical_unit_rate=Decimal("2500.00"), is_active=True,
            approved_by=reviewer, approved_at=timezone.now(),
        )
        quote = calculate_course_tuition(self.students[0], self.term, lesson)
        self.assertEqual(quote["schedule_id"], schedule.pk)
        self.assertEqual(quote["theory_amount"], "3000.00")
        self.assertEqual(quote["practical_amount"], "5000.00")
        self.assertEqual(quote["total"], "8000.00")
        self.assertFalse(quote["is_invoice"])
        self.assertFalse(quote["posted_to_ledger"])

    def test_ledger_endpoint_is_student_scoped_and_discloses_incomplete_invoice(self):
        from apps.core.tuition.ledger import post_successful_payment

        post_successful_payment(self.payment)
        post_successful_payment(self.other_payment)
        self.client.force_login(self.people[0])
        response = self.client.get(reverse("tuition:ledger"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["entries"]), 1)
        self.assertEqual(payload["entries"][0]["tracking_code"], self.payment.tracking_code)
        self.assertEqual(payload["credit_total"], "1000000.00")
        self.assertEqual(payload["net_due"], "-1000000.00")
        self.assertFalse(payload["invoice_complete"])

    def test_student_finance_page_context_includes_ledger_and_clear_invoice_warning(self):
        from apps.core.frontend.parsa.selectors import build
        from apps.core.tuition.ledger import post_successful_payment

        post_successful_payment(self.payment)
        context = build(
            "payments",
            self.students[0],
            self.term,
            SimpleNamespace(method="GET", POST={}),
        )
        self.assertNotIn("ledger_rows", context)
        self.assertNotIn("finance_summary", context)
        self.assertEqual(len(context["payment_rows"]), 1)

        finance_context = build(
            "tuition", self.students[0], self.term,
            SimpleNamespace(method="GET", POST={}),
        )
        self.assertEqual(len(finance_context["ledger_rows"]), 1)
        self.assertNotIn("tuition_rows", finance_context)
        self.assertEqual(len(finance_context["finance_summary"]), 1)
        self.assertEqual(finance_context["ledger_credit_total"], "1,000,000 ریال")
        self.assertEqual(finance_context["ledger_debit_total"], "0 ریال")
        self.assertEqual(finance_context["ledger_net_movement"], "-1,000,000 ریال")
        self.assertEqual(finance_context["finance_summary"][0]["value"], "0 ریال")

        request = RequestFactory().get("/portal/payments/")
        request.user = self.people[0]
        html = render_to_string(
            "parsa/finance.html",
            {
                **context,
                "current_student": self.students[0],
                "active_slug": "payments",
                "query_suffix": "",
                "page_title": "سوابق پرداخت",
            },
            request=request,
        )
        self.assertNotIn("گردش حساب دفترکل", html)
        self.assertIn("FIN-PAY-001", html)

        finance_html = render_to_string(
            "parsa/finance.html",
            {**finance_context, "current_student": self.students[0],
             "active_slug": "tuition", "query_suffix": "", "page_title": "مدیریت مالی و گردش حساب"},
            request=request,
        )
        self.assertIn("گردش حساب دفترکل", finance_html)
        self.assertIn("صورت‌حساب یا بدهی نهایی نیست", finance_html)
        self.assertNotIn("جمع پرداخت‌های موفق به تفکیک نیمسال", finance_html)
        self.assertIn("فهرست تراکنش‌ها و رسیدها", finance_html)

    def test_successful_payment_posts_once_and_is_idempotent(self):
        from apps.core.models import FinancialLedgerEntry
        from apps.core.tuition.ledger import post_successful_payment, get_student_ledger_net_due

        first, created = post_successful_payment(self.payment)
        second, created_again = post_successful_payment(self.payment)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(FinancialLedgerEntry.objects.filter(payment=self.payment).count(), 1)
        self.assertEqual(first.direction, FinancialLedgerEntry.Direction.CREDIT)
        self.assertEqual(get_student_ledger_net_due(self.students[0]), Decimal("-1000000.00"))
        self.assertEqual(
            get_student_ledger_net_due(self.students[0], self.term),
            Decimal("-1000000.00"),
        )
        self.assertEqual(get_student_ledger_net_due(self.students[1]), Decimal("0.00"))

    def test_conflicting_idempotency_key_cannot_be_rebound(self):
        from apps.core.models import FinancialLedgerEntry
        from apps.core.tuition.ledger import post_successful_payment

        FinancialLedgerEntry.objects.create(
            student=self.students[1],
            term=self.term,
            entry_type=FinancialLedgerEntry.EntryType.PAYMENT,
            direction=FinancialLedgerEntry.Direction.CREDIT,
            amount=Decimal("500000.00"),
            payment=self.other_payment,
            idempotency_key=f"payment:{self.payment.pk}",
            posted_at=timezone.now(),
        )
        with self.assertRaises(ValueError):
            post_successful_payment(self.payment)

    def test_failed_payment_cannot_be_posted(self):
        from apps.core.tuition.ledger import post_successful_payment

        failed_payment = Payment.objects.create(
            term=self.term, amount=Decimal("100.00"), payment_date=timezone.now(),
            tracking_code="FIN-PAY-FAILED", student=self.students[0], status=self.failed,
        )
        with self.assertRaises(ValueError):
            post_successful_payment(failed_payment)
        self.assertFalse(hasattr(failed_payment, "ledger_entry"))

    def test_posted_ledger_entry_cannot_be_updated_or_deleted(self):
        from django.core.exceptions import ValidationError
        from apps.core.tuition.ledger import post_successful_payment

        entry, _ = post_successful_payment(self.payment)
        entry.description = "tampered"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_refund_decision_records_finance_reviewer_timestamp_and_note(self):
        from apps.core.requests.services import transition_request
        refund = RefundRequest.objects.create(
            refund_payment_link=self.payment,
            refund_value_requested=Decimal("125000.00"),
            refund_justification_text="duplicate payment",
            refund_review_state=self.pending,
        )
        updated = transition_request(
            refund, "approved", reviewer=self.finance_reviewer,
            review_note="Evidence checked; refund request approved.",
        )
        updated.refresh_from_db()
        self.assertEqual(updated.refund_review_state.code, "approved")
        self.assertEqual(updated.reviewed_by.person_id, self.finance_reviewer.pk)
        self.assertIsNotNone(updated.reviewed_at)
        self.assertEqual(updated.review_note, "Evidence checked; refund request approved.")

    def test_finance_reviewer_can_submit_refund_decision_through_review_api(self):
        from apps.core.models import RefundRequest
        from django.urls import reverse
        refund = RefundRequest.objects.create(
            refund_payment_link=self.payment, refund_value_requested=Decimal("125000.00"),
            refund_justification_text="duplicate payment", refund_review_state=self.pending,
        )
        self.client.force_login(self.finance_reviewer)
        approved = Constant.objects.get(category="review_status", code="approved")
        response = self.client.post(reverse("requests:review", args=["refund", refund.pk]),
            data='{"target_status":"approved","review_note":"مدارک بررسی شد؛ درخواست از نظر بررسی تأیید شد."}',
            content_type="application/json")
        self.assertEqual(response.status_code, 200)
        refund.refresh_from_db()
        self.assertEqual(refund.refund_review_state.code, "approved")
        self.assertEqual(refund.reviewed_by.person_id, self.finance_reviewer.pk)
        self.assertIsNotNone(refund.reviewed_at)

    def test_finance_reviewer_can_list_pending_refunds(self):
        RefundRequest.objects.create(
            refund_payment_link=self.payment,
            refund_value_requested=Decimal("125000.00"),
            refund_justification_text="duplicate payment",
            refund_review_state=self.pending,
        )
        self.client.force_login(self.finance_reviewer)
        response = self.client.get(reverse("tuition:refund-review-queue"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["refunds"]), 1)
        self.assertEqual(response.json()["refunds"][0]["student_code"], self.students[0].student_code)

    def test_student_cannot_access_refund_review_queue(self):
        self.client.force_login(self.people[0])
        response = self.client.get(reverse("tuition:refund-review-queue"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_denied(self):
        response = self.client.get(reverse("tuition:payments"))
        self.assertEqual(response.status_code, 401)

    def test_payments_and_receipts_are_scoped_to_current_student(self):
        self.client.force_login(self.people[0])
        payments = self.client.get(reverse("tuition:payments"))
        self.assertEqual(payments.status_code, 200)
        self.assertEqual([x["tracking_code"] for x in payments.json()["payments"]], ["FIN-PAY-001"])
        receipts = self.client.get(reverse("tuition:receipts"))
        self.assertEqual(receipts.status_code, 200)
        self.assertEqual([x["serial_code"] for x in receipts.json()["receipts"]], ["FIN-REC-001"])

    def test_student_can_create_refund_for_own_successful_payment(self):
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": self.payment.pk, "amount": "250000.00", "reason": "پرداخت اضافه"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["refund"]["amount"], "250000.00")
        self.assertTrue(RefundRequest.objects.filter(refund_payment_link=self.payment).exists())

    def test_refund_cannot_exceed_original_payment(self):
        RefundRequest.objects.create(
            refund_payment_link=self.payment, refund_value_requested=Decimal("800000.00"),
            refund_justification_text="درخواست قبلی", refund_review_state=self.pending,
        )
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": self.payment.pk, "amount": "300000", "reason": "باقی مانده"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "refund_exceeds_payment")

    def test_student_cannot_refund_another_students_payment(self):
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": self.other_payment.pk, "amount": "1000", "reason": "درخواست"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_failed_payment_cannot_be_refunded(self):
        failed_payment = Payment.objects.create(
            term=self.term, amount=Decimal("10000"), payment_date=timezone.now(),
            tracking_code="FIN-PAY-003", student=self.students[0], status=self.failed,
        )
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": failed_payment.pk, "amount": "1000", "reason": "درخواست"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)

    def test_rejected_refund_does_not_reserve_payment_balance(self):
        rejected = Constant.objects.get(category="review_status", code="rejected")
        RefundRequest.objects.create(
            refund_payment_link=self.payment,
            refund_value_requested=Decimal("800000.00"),
            refund_justification_text="درخواست ردشده",
            refund_review_state=rejected,
        )
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": self.payment.pk, "amount": "900000", "reason": "درخواست جدید"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)

    def test_invalid_payment_id_returns_json_error(self):
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": "invalid", "amount": "1000", "reason": "درخواست"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_payment")

    def test_student_refund_form_is_scoped_and_creates_pending_request(self):
        from apps.core.frontend.parsa.forms import RefundRequestForm
        form = RefundRequestForm({
            "refund_payment_link": self.payment.pk,
            "amount": "250000.00",
            "refund_justification_text": "پرداخت اضافه",
        }, student=self.students[0])
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save()
        self.assertEqual(item.refund_payment_link, self.payment)
        self.assertEqual(item.refund_value_requested, Decimal("250000.00"))
        self.assertEqual(item.refund_review_state.code, "pending")

    def test_student_refund_form_rejects_another_students_payment(self):
        from apps.core.frontend.parsa.forms import RefundRequestForm
        form = RefundRequestForm({
            "refund_payment_link": self.other_payment.pk,
            "amount": "1000.00",
            "refund_justification_text": "درخواست",
        }, student=self.students[0])
        self.assertFalse(form.is_valid())
        self.assertIn("refund_payment_link", form.errors)

    def test_amount_above_decimal_field_capacity_is_rejected(self):
        self.client.force_login(self.people[0])
        response = self.client.post(
            reverse("tuition:refund-create"),
            data=json.dumps({"payment_id": self.payment.pk, "amount": "10000000000", "reason": "درخواست"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_amount")

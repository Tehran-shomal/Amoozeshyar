import json
from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.core.models import (
    AcademicManagementScope, Constant, Department, EducationalChangeLog, Faculty,
    Field, Person, Proposal, Role, Student, UserAccount,
)


class ThesisProposalAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.submitted, _ = Constant.objects.get_or_create(category="proposal_status", code="submitted", defaults={"label": "ثبت‌شده"})
        cls.in_review, _ = Constant.objects.get_or_create(category="proposal_status", code="in_review", defaults={"label": "در حال بررسی"})
        cls.approved, _ = Constant.objects.get_or_create(category="proposal_status", code="approved", defaults={"label": "تأیید شده"})
        cls.status_change, _ = Constant.objects.get_or_create(category="change_type", code="status_change", defaults={"label": "تغییر وضعیت"})
        faculty = Faculty.objects.create(faculty_name="دانشکده پایان‌نامه", faculty_code="THA")
        department = Department.objects.create(faculty=faculty, department_name="گروه پایان‌نامه", department_code="THA")
        field = Field.objects.create(department=department, field_name="رشته پایان‌نامه", field_code="THA")
        cls.person = Person.objects.create_user(username="thesis-student", password="Test@123456", first_name="دانشجو", last_name="اول", email="thesis@example.com", national_id="9913000001", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.person, student_code="THA-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)
        cls.faculty, cls.department, cls.field = faculty, department, field
        cls.other_person = Person.objects.create_user(username="thesis-other", password="Test@123456", first_name="دانشجو", last_name="دوم", email="thesis2@example.com", national_id="9913000002", birth_date=date(2000, 2, 1), birth_place="تهران")
        cls.other_student = Student.objects.create(person=cls.other_person, student_code="THA-002", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_anonymous_access_is_rejected(self):
        self.assertEqual(self.client.get(reverse("thesis:list")).status_code, 401)

    def test_student_can_create_and_list_own_proposal(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("thesis:create"), {"title": "پژوهش آزمایشی", "description": "شرح پژوهش"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["proposal"]["status"]["code"], "submitted")
        self.assertEqual(len(self.client.get(reverse("thesis:list")).json()["proposals"]), 1)

    def test_student_cannot_read_another_students_proposal(self):
        item = Proposal.objects.create(proposal_student_link=self.other_student, proposal_title="خصوصی", proposal_description="شرح", proposal_status=self.submitted)
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("thesis:detail", args=[item.pk])).status_code, 404)


    def _login_account(self, role_name, username):
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        person = Person.objects.create_user(username=username, password="Test@123456", first_name="بازبین", last_name="آموزشی", email=f"{username}@example.com", national_id=f"991399{UserAccount.objects.count():04d}", birth_date=date(1980, 1, 1), birth_place="تهران")
        role, _ = Role.objects.get_or_create(role_name=role_name)
        account = UserAccount.objects.create(person=person, role=role, username=f"{username}-account", password="unused")
        self.client.force_login(person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = account.pk
        session.save()
        return account

    def test_education_officer_reviews_proposal_and_records_history(self):
        proposal = Proposal.objects.create(proposal_student_link=self.student, proposal_title="موضوع", proposal_description="شرح", proposal_status=self.submitted)
        reviewer = self._login_account("education_officer", "thesis-reviewer")
        before = EducationalChangeLog.objects.count()
        response = self.post_json(reverse("thesis:review", args=[proposal.pk]), {"status_code": "approved", "review_note": "تأیید شد"})
        self.assertEqual(response.status_code, 200, response.content)
        proposal.refresh_from_db()
        self.assertEqual(proposal.proposal_status_id, self.approved.pk)
        self.assertEqual(EducationalChangeLog.objects.count(), before + 1)
        log = EducationalChangeLog.objects.latest("log_id")
        self.assertEqual(log.changed_by_id, reviewer.pk)
        self.assertEqual(log.student_id, self.student.pk)
        self.assertEqual(log.change_type_id, self.status_change.pk)
        self.assertIn("تأیید شد", log.description)

    def test_student_cannot_review_proposal(self):
        proposal = Proposal.objects.create(proposal_student_link=self.student, proposal_title="موضوع", proposal_description="شرح", proposal_status=self.submitted)
        self.client.force_login(self.person)
        response = self.post_json(reverse("thesis:review", args=[proposal.pk]), {"status_code": "approved"})
        self.assertEqual(response.status_code, 403)
        proposal.refresh_from_db()
        self.assertEqual(proposal.proposal_status_id, self.submitted.pk)

    def test_invalid_proposal_status_is_rejected_without_history(self):
        proposal = Proposal.objects.create(proposal_student_link=self.student, proposal_title="موضوع", proposal_description="شرح", proposal_status=self.submitted)
        self._login_account("admin", "thesis-admin")
        before = EducationalChangeLog.objects.count()
        response = self.post_json(reverse("thesis:review", args=[proposal.pk]), {"status_code": "not_a_status"})
        self.assertEqual(response.status_code, 400)
        proposal.refresh_from_db()
        self.assertEqual(proposal.proposal_status_id, self.submitted.pk)
        self.assertEqual(EducationalChangeLog.objects.count(), before)

    def test_faculty_manager_cannot_review_proposal_outside_scope(self):
        other_faculty = Faculty.objects.create(faculty_name="دانشکده دیگر", faculty_code="THB")
        other_department = Department.objects.create(faculty=other_faculty, department_name="گروه دیگر", department_code="THB")
        other_field = Field.objects.create(department=other_department, field_name="رشته دیگر", field_code="THB")
        outside_person = Person.objects.create_user(username="thesis-outside", password="Test@123456", first_name="دانشجو", last_name="خارج", email="thesis-outside@example.com", national_id="9913000003", birth_date=date(2000, 3, 1), birth_place="تهران")
        other_student = Student.objects.create(person=outside_person, student_code="THA-OUT", educational_level=self.student.educational_level, field=other_field, application_date=date(2022, 9, 1), status=self.student.status)
        proposal = Proposal.objects.create(proposal_student_link=other_student, proposal_title="خارج از محدوده", proposal_description="شرح", proposal_status=self.submitted)
        reviewer = self._login_account("faculty_manager", "thesis-faculty-manager")
        AcademicManagementScope.objects.create(user_account=reviewer, faculty=self.faculty)
        response = self.post_json(reverse("thesis:review", args=[proposal.pk]), {"status_code": "approved"})
        self.assertEqual(response.status_code, 404)
        proposal.refresh_from_db()
        self.assertEqual(proposal.proposal_status_id, self.submitted.pk)

    def test_invalid_proposal_is_rejected(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("thesis:create"), {"title": "", "description": ""})
        self.assertEqual(response.status_code, 400)

    def test_proposal_creation_rejects_client_supplied_owner_or_status(self):
        self.client.force_login(self.person)
        response = self.post_json(reverse("thesis:create"), {
            "title": "پژوهش آزمایشی", "description": "شرح پژوهش",
            "proposal_student_link": self.other_student.pk, "proposal_status": self.approved.pk,
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Proposal.objects.filter(proposal_student_link=self.student).exists())


    def test_management_queue_is_role_protected_and_lists_proposals(self):
        proposal = Proposal.objects.create(proposal_student_link=self.student, proposal_title="صف مدیریتی", proposal_description="شرح", proposal_status=self.submitted)
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("thesis:management-list")).status_code, 403)
        self._login_account("education_officer", "thesis-queue-reviewer")
        response = self.client.get(reverse("thesis:management-list"))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row["id"] for row in response.json()["proposals"]], [proposal.pk])
        self.assertEqual(response.json()["proposals"][0]["student_code"], self.student.student_code)

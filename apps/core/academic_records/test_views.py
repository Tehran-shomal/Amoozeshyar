from datetime import date
from django.test import TestCase
from django.urls import reverse
from apps.core.models import (
    AcademicManagementScope, Constant, Curriculum, Department, EducationalChangeLog, Faculty,
    Field, GraduationAudit, Lesson, Person, Student, Teacher,
    ThesisProgressReport, UserAccount, Role,
)


class AcademicRecordsAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.grad_status = Constant.objects.create(category="graduation_status", code="under_review", label="در حال بررسی")
        cls.eligible_status = Constant.objects.create(category="graduation_status", code="eligible", label="واجد شرایط")
        cls.change_type = Constant.objects.create(category="change_type", code="grade_change", label="تغییر نمره")
        cls.status_change_type = Constant.objects.create(category="change_type", code="status_change", label="تغییر وضعیت تحصیلی")
        cls.thesis_status = Constant.objects.create(category="thesis_review_status", code="pending", label="در انتظار")
        Constant.objects.get_or_create(category="thesis_review_status", code="approved", defaults={"label": "Approved"})
        faculty = Faculty.objects.create(faculty_name="دانشکده رکورد", faculty_code="REC")
        department = Department.objects.create(faculty=faculty, department_name="گروه رکورد", department_code="REC")
        field = Field.objects.create(department=department, field_name="رشته رکورد", field_code="REC")
        cls.student_person = Person.objects.create_user(username="records-student", password="Test@123456", first_name="دانشجو", last_name="رکورد", email="records-student@example.com", national_id="9913000101", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.student_person, student_code="REC-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)
        cls.other_person = Person.objects.create_user(username="records-other", password="Test@123456", first_name="دانشجوی", last_name="دیگر", email="records-other@example.com", national_id="9913000102", birth_date=date(2000, 2, 1), birth_place="تهران")
        cls.other_student = Student.objects.create(person=cls.other_person, student_code="REC-002", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)
        cls.teacher_person = Person.objects.create_user(username="records-teacher", password="Test@123456", first_name="استاد", last_name="رکورد", email="records-teacher@example.com", national_id="9913000103", birth_date=date(1980, 1, 1), birth_place="تهران")
        cls.teacher = Teacher.objects.create(person=cls.teacher_person, teacher_code="REC-T1", department=department, hire_date=date(2010, 1, 1))
        cls.admin_person = Person.objects.create_user(username="records-admin", password="Test@123456", first_name="Admin", last_name="Records", email="records-admin@example.com", national_id="9913000104", birth_date=date(1980, 1, 1), birth_place="Berlin")
        admin_role = Role.objects.create(role_name="admin")
        cls.admin_account = UserAccount.objects.create(person=cls.admin_person, role=admin_role, username="records-admin-account", password="unused")
        lesson = Lesson.objects.create(title="درس چارت", lesson_code="REC-L1", theory_units=2, practical_units=0, department=department)
        curriculum = Curriculum.objects.create(field=field, lesson=lesson, recommended_term=1, calculated_units=2)
        cls.audit = GraduationAudit.objects.create(student=cls.student, curriculum=curriculum, graduation_status=cls.grad_status)
        cls.log = EducationalChangeLog.objects.create(student=cls.student, change_type=cls.change_type, changed_by=cls._account(cls.teacher_person), description="ثبت تغییر آموزشی")
        cls.report = ThesisProgressReport.objects.create(student=cls.student, teacher=cls.teacher, report_content="گزارش پیشرفت", review_status=cls.thesis_status)
        cls.other_report = ThesisProgressReport.objects.create(student=cls.other_student, teacher=cls.teacher, report_content="گزارش خصوصی", review_status=cls.thesis_status)

    @staticmethod
    def _account(person):
        role, _ = Role.objects.get_or_create(role_name="professor")
        return UserAccount.objects.create(person=person, role=role, username=f"account-{person.username}", password="unused")

    def _login_admin(self):
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        self.client.force_login(self.admin_person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = self.admin_account.pk
        session.save()

    def test_admin_can_create_graduation_audit_and_change_log(self):
        import json
        self._login_admin()
        audit_response = self.client.post(reverse("academic_records:graduation-audit-create"), data=json.dumps({"student_id": self.other_student.pk, "curriculum_id": self.audit.curriculum_id}), content_type="application/json")
        log_response = self.client.post(reverse("academic_records:educational-change-log-create"), data=json.dumps({"student_id": self.other_student.pk, "change_type_id": self.change_type.pk, "description": "Audit note"}), content_type="application/json")
        self.assertEqual(audit_response.status_code, 201, audit_response.content)
        self.assertEqual(log_response.status_code, 201, log_response.content)

    def test_admin_changes_graduation_status_and_records_educational_history(self):
        import json
        self._login_admin()
        # The test student has completed all units in the active curriculum.
        self.student.passed_units = 2
        self.student.save(update_fields=["passed_units"])
        before_count = EducationalChangeLog.objects.count()
        response = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[self.audit.pk]),
            data=json.dumps({"status_code": "eligible"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.graduation_status_id, self.eligible_status.pk)
        self.assertEqual(EducationalChangeLog.objects.count(), before_count + 1)
        log = EducationalChangeLog.objects.latest("log_id")
        self.assertEqual(log.student_id, self.student.pk)
        self.assertEqual(log.changed_by_id, self.admin_account.pk)
        self.assertEqual(log.change_type_id, self.status_change_type.pk)
        self.assertIn("در حال بررسی", log.description)
        self.assertIn("واجد شرایط", log.description)

    def test_graduation_status_cannot_be_eligible_with_remaining_units(self):
        import json
        self._login_admin()
        before_count = EducationalChangeLog.objects.count()
        response = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[self.audit.pk]),
            data=json.dumps({"status_code": "eligible"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json()["error"]["code"], "graduation_requirements_incomplete")
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.graduation_status_id, self.grad_status.pk)
        self.assertEqual(EducationalChangeLog.objects.count(), before_count)

    def test_graduation_status_change_rejects_unknown_status_without_mutation(self):
        import json
        self._login_admin()
        before_count = EducationalChangeLog.objects.count()
        response = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[self.audit.pk]),
            data=json.dumps({"status_code": "made_up_status"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.graduation_status_id, self.grad_status.pk)
        self.assertEqual(EducationalChangeLog.objects.count(), before_count)

    def test_student_cannot_change_graduation_status(self):
        import json
        self.client.force_login(self.student_person)
        response = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[self.audit.pk]),
            data=json.dumps({"status_code": "eligible"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.graduation_status_id, self.grad_status.pk)

    def test_admin_creates_report_and_assigned_teacher_reviews_it(self):
        import json
        self._login_admin()
        response = self.client.post(reverse("academic_records:thesis-progress-report-create"), data=json.dumps({"student_id": self.other_student.pk, "teacher_id": self.teacher.pk, "content": "Progress report"}), content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        report_id = response.json()["report"]["id"]
        self.client.force_login(self.teacher_person)
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        teacher_account = UserAccount.objects.get(person=self.teacher_person, role__role_name="professor")
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = teacher_account.pk
        session.save()
        before_count = EducationalChangeLog.objects.count()
        reviewed = self.client.post(reverse("academic_records:thesis-progress-report-review", args=[report_id]), data=json.dumps({"status": "approved"}), content_type="application/json")
        self.assertEqual(reviewed.status_code, 200, reviewed.content)
        self.assertEqual(reviewed.json()["report"]["review_status"]["code"], "approved")
        self.assertEqual(EducationalChangeLog.objects.count(), before_count + 1)
        log = EducationalChangeLog.objects.latest("log_id")
        self.assertEqual(log.changed_by_id, teacher_account.pk)
        self.assertEqual(log.student_id, self.other_student.pk)
        self.assertEqual(log.change_type_id, self.status_change_type.pk)

    def test_teacher_review_requires_active_role_account(self):
        self.client.force_login(self.teacher_person)
        response = self.client.post(
            reverse("academic_records:thesis-progress-report-review", args=[self.report.pk]),
            data='{"status": "approved"}', content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertEqual(self.report.review_status_id, self.thesis_status.pk)

    def test_teacher_review_rejects_unknown_fields_and_duplicate_status(self):
        import json
        self.client.force_login(self.teacher_person)
        teacher_account = UserAccount.objects.get(person=self.teacher_person, role__role_name="professor")
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = teacher_account.pk
        session.save()
        url = reverse("academic_records:thesis-progress-report-review", args=[self.report.pk])
        unknown = self.client.post(url, data=json.dumps({"status": "approved", "teacher_id": self.teacher.pk}), content_type="application/json")
        self.assertEqual(unknown.status_code, 400)
        approved = Constant.objects.get(category="thesis_review_status", code="approved")
        self.report.review_status = approved
        self.report.save(update_fields=["review_status"])
        before_count = EducationalChangeLog.objects.count()
        duplicate = self.client.post(url, data=json.dumps({"status": "approved"}), content_type="application/json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(EducationalChangeLog.objects.count(), before_count)

    def test_anonymous_requests_are_rejected(self):
        for name in ("academic_records:graduation-audits", "academic_records:educational-change-logs", "academic_records:thesis-progress-reports"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 401)

    def test_student_sees_only_own_graduation_audits_and_logs(self):
        self.client.force_login(self.student_person)
        audits = self.client.get(reverse("academic_records:graduation-audits")).json()["graduation_audits"]
        logs = self.client.get(reverse("academic_records:educational-change-logs")).json()["change_logs"]
        self.assertEqual([x["id"] for x in audits], [self.audit.pk])
        self.assertEqual([x["id"] for x in logs], [self.log.pk])

    def test_student_sees_only_own_thesis_reports(self):
        self.client.force_login(self.student_person)
        response = self.client.get(reverse("academic_records:thesis-progress-reports"))
        self.assertEqual([x["id"] for x in response.json()["reports"]], [self.report.pk])

    def test_teacher_sees_only_reports_assigned_to_them(self):
        self.client.force_login(self.teacher_person)
        response = self.client.get(reverse("academic_records:thesis-progress-reports"))
        self.assertEqual({x["id"] for x in response.json()["reports"]}, {self.report.pk, self.other_report.pk})

    def test_student_cannot_read_other_student_report(self):
        self.client.force_login(self.student_person)
        response = self.client.get(reverse("academic_records:thesis-progress-report-detail", args=[self.other_report.pk]))
        self.assertEqual(response.status_code, 404)

    def test_dual_student_teacher_profile_sees_scoped_union(self):
        dual_teacher = Teacher.objects.create(person=self.student_person, teacher_code="REC-DUAL", department=self.student.field.department, hire_date=date(2020, 1, 1))
        assigned = ThesisProgressReport.objects.create(student=self.other_student, teacher=dual_teacher, report_content="Assigned", review_status=self.thesis_status)
        self.client.force_login(self.student_person)
        response = self.client.get(reverse("academic_records:thesis-progress-reports"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.json()["reports"]}, {self.report.pk, assigned.pk})

    def test_admin_lists_all_graduation_audits_and_change_logs(self):
        self._login_admin()
        other_audit = GraduationAudit.objects.create(student=self.other_student, curriculum=self.audit.curriculum, graduation_status=self.grad_status)
        other_log = EducationalChangeLog.objects.create(student=self.other_student, change_type=self.change_type, changed_by=self.admin_account, description="مدیریتی")
        audits = self.client.get(reverse("academic_records:graduation-audits"))
        logs = self.client.get(reverse("academic_records:educational-change-logs"))
        self.assertEqual(audits.status_code, 200)
        self.assertEqual(logs.status_code, 200)
        self.assertEqual({row["id"] for row in audits.json()["graduation_audits"]}, {self.audit.pk, other_audit.pk})
        self.assertEqual({row["id"] for row in logs.json()["change_logs"]}, {self.log.pk, other_log.pk})

    def test_faculty_manager_lists_only_records_in_its_scope(self):
        outside_faculty = Faculty.objects.create(faculty_name="دانشکده خارج از محدوده", faculty_code="OUT")
        outside_department = Department.objects.create(faculty=outside_faculty, department_name="گروه خارج", department_code="OUT")
        outside_field = Field.objects.create(department=outside_department, field_name="رشته خارج", field_code="OUT")
        other_level = Constant.objects.create(category="educational_level", code="master", label="کارشناسی ارشد")
        outside_student = Student.objects.create(person=self.other_person, student_code="OUT-001", educational_level=other_level, field=outside_field, application_date=date(2023, 9, 1))
        outside_audit = GraduationAudit.objects.create(student=outside_student, curriculum=Curriculum.objects.create(field=outside_field, lesson=self.audit.curriculum.lesson, recommended_term=1, calculated_units=2), graduation_status=self.grad_status)
        manager_role = Role.objects.create(role_name="faculty_manager")
        manager_account = UserAccount.objects.create(person=self.admin_person, role=manager_role, username="faculty-scope-manager", password="unused")
        AcademicManagementScope.objects.create(user_account=manager_account, faculty=self.student.field.department.faculty)
        from apps.core.accounts.services import USER_ACCOUNT_SESSION_KEY
        self.client.force_login(self.admin_person)
        session = self.client.session
        session[USER_ACCOUNT_SESSION_KEY] = manager_account.pk
        session.save()
        response = self.client.get(reverse("academic_records:graduation-audits"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.json()["graduation_audits"]}, {self.audit.pk})
        self.assertNotIn(outside_audit.pk, {row["id"] for row in response.json()["graduation_audits"]})
        import json
        denied_update = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[outside_audit.pk]),
            data=json.dumps({"status_code": "eligible"}),
            content_type="application/json",
        )
        self.assertEqual(denied_update.status_code, 404)
        outside_audit.refresh_from_db()
        self.assertEqual(outside_audit.graduation_status_id, self.grad_status.pk)

    def test_admin_can_list_and_read_all_thesis_reports(self):
        self._login_admin()
        response = self.client.get(reverse("academic_records:thesis-progress-reports"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.json()["reports"]}, {self.report.pk, self.other_report.pk})
        detail = self.client.get(reverse("academic_records:thesis-progress-report-detail", args=[self.other_report.pk]))
        self.assertEqual(detail.status_code, 200)
    def test_graduation_audit_create_rejects_unexpected_fields(self):
        import json
        self._login_admin()
        response = self.client.post(
            reverse("academic_records:graduation-audit-create"),
            data=json.dumps({"student_id": self.other_student.pk, "curriculum_id": self.audit.curriculum_id, "graduation_status": "eligible"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(GraduationAudit.objects.filter(student=self.other_student).exists())

    def test_graduation_status_update_rejects_unexpected_fields(self):
        import json
        self._login_admin()
        response = self.client.post(
            reverse("academic_records:graduation-audit-status", args=[self.audit.pk]),
            data=json.dumps({"status_code": "eligible", "student_id": self.other_student.pk}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.audit.refresh_from_db()
        self.assertEqual(self.audit.graduation_status_id, self.grad_status.pk)

    def test_change_log_create_rejects_unexpected_fields(self):
        import json
        self._login_admin()
        before_count = EducationalChangeLog.objects.count()
        response = self.client.post(
            reverse("academic_records:educational-change-log-create"),
            data=json.dumps({"student_id": self.other_student.pk, "change_type_id": self.change_type.pk, "changed_by": self.teacher.pk}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EducationalChangeLog.objects.count(), before_count)

    def test_thesis_report_create_rejects_unexpected_fields(self):
        import json
        self._login_admin()
        response = self.client.post(
            reverse("academic_records:thesis-progress-report-create"),
            data=json.dumps({"student_id": self.other_student.pk, "teacher_id": self.teacher.pk, "content": "Test", "review_status": "approved"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ThesisProgressReport.objects.filter(student=self.other_student, report_content="Test").exists())


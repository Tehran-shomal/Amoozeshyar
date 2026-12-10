import json
from datetime import date, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import (
    Classroom,
    Constant,
    CourseOffering,
    Department,
    Enrollment,
    Faculty,
    Field,
    Grade,
    GradeAppeal,
    SecurityAuditEvent,
    Lesson,
    Notification,
    Person,
    Role,
    Student,
    Teacher,
    TeacherSurvey,
    Term,
    UserAccount,
)


class GradingAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        def constant(category, code, label):
            constant, _ = Constant.objects.get_or_create(
                category=category,
                code=code,
                defaults={"label": label},
            )
            return constant

        enrollment_status = constant(
            "enrollment_status", "registered", "ثبت‌نام‌شده"
        )
        semester = constant("semester", "mehr", "مهر")
        day = constant("day_of_week", "saturday", "شنبه")
        educational_level = constant(
            "educational_level", "bachelor", "کارشناسی"
        )
        student_status = constant("student_status", "active", "فعال")
        cls.appeal_submitted = constant(
            "appeal_status", "submitted", "ثبت‌شده"
        )
        cls.grade_notification_type = constant(
            "notification_type", "grade", "نمره"
        )

        cls.faculty = Faculty.objects.create(
            faculty_name="دانشکده تست نمرات",
            faculty_code="GRD",
        )
        cls.department = Department.objects.create(
            faculty=cls.faculty,
            department_name="گروه تست نمرات",
            department_code="GRD",
        )
        cls.field = Field.objects.create(
            department=cls.department,
            field_name="رشته تست نمرات",
            field_code="GRD",
        )

        cls.student_person = cls.make_person(
            "grading-student", "9811000001"
        )
        cls.professor_person = cls.make_person(
            "grading-professor", "9811000002"
        )

        cls.student = Student.objects.create(
            person=cls.student_person,
            student_code="GRD-S-001",
            educational_level=educational_level,
            field=cls.field,
            application_date=date(2022, 9, 23),
            status=student_status,
        )

        student_role = Role.objects.create(role_name="student")
        professor_role = Role.objects.create(role_name="professor")

        cls.student_account = UserAccount.objects.create(
            person=cls.student_person,
            role=student_role,
            username="grading-student-account",
            password="not-used",
        )
        cls.professor_account = UserAccount.objects.create(
            person=cls.professor_person,
            role=professor_role,
            username="grading-professor-account",
            password="not-used",
        )

        now = timezone.now()
        cls.term = Term.objects.create(
            term_code="GRD-1405",
            semester=semester,
            academic_year="1405-1406",
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=150),
            registration_start=now - timedelta(days=10),
            registration_end=now + timedelta(days=10),
            add_drop_start=now - timedelta(days=5),
            add_drop_end=now + timedelta(days=15),
            emergency_drop_start=now + timedelta(days=20),
            emergency_drop_end=now + timedelta(days=25),
            is_active=True,
        )

        teacher = Teacher.objects.create(
            person=cls.professor_person,
            teacher_code="GRD-T-001",
            department=cls.department,
            hire_date=date(2015, 9, 1),
        )

        lesson = Lesson.objects.create(
            lesson_code="GRD-L-001",
            title="درس آزمایشی نمرات",
            theory_units=3,
            practical_units=0,
            department=cls.department,
        )

        classroom = Classroom.objects.create(
            building_name="ساختمان تست",
            room_number="GRD-01",
            capacity=40,
            classroom_type="کلاس",
        )

        cls.offering = CourseOffering.objects.create(
            lesson=lesson,
            term=cls.term,
            teacher=teacher,
            capacity=30,
            day_of_week=day,
            start_time=time(8, 0),
            end_time=time(10, 0),
            classroom=classroom,
            is_active=True,
        )

        cls.enrollment = Enrollment.objects.create(
            student=cls.student,
            offering=cls.offering,
            status=enrollment_status,
        )

    @classmethod
    def make_person(cls, username, national_id):
        return Person.objects.create_user(
            username=username,
            password="TestPassword@123",
            first_name=username,
            last_name="آزمایش",
            email=f"{username}@example.com",
            national_id=national_id,
            birth_date=date(2001, 1, 1),
            birth_place="تهران",
        )

    def authenticate_account(self, person, account):
        self.client.force_login(person)
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()

    def post_json(self, url, payload):
        return self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def put_json(self, url, payload):
        return self.client.put(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_grade_save_recalculates_weighted_gpa_and_passed_units_excluding_dropped_courses(self):
        dropped_status, _ = Constant.objects.get_or_create(
            category="enrollment_status", code="dropped", defaults={"label": "حذف‌شده"}
        )
        second_lesson = Lesson.objects.create(
            lesson_code="GRD-L-002", title="درس یک واحدی", theory_units=1,
            practical_units=0, department=self.department,
        )
        second_offering = CourseOffering.objects.create(
            lesson=second_lesson, term=self.term,
            teacher=Teacher.objects.get(person=self.professor_person),
            capacity=30, day_of_week=self.offering.day_of_week,
            start_time=time(10, 0), end_time=time(11, 0),
            classroom=self.offering.classroom, is_active=True,
        )
        second_enrollment = Enrollment.objects.create(
            student=self.student, offering=second_offering,
            status=Constant.objects.get(category="enrollment_status", code="registered"),
        )
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=second_enrollment, score=Decimal("10.00"))

        dropped_lesson = Lesson.objects.create(
            lesson_code="GRD-L-003", title="درس حذف‌شده", theory_units=2,
            practical_units=0, department=self.department,
        )
        dropped_offering = CourseOffering.objects.create(
            lesson=dropped_lesson, term=self.term,
            teacher=Teacher.objects.get(person=self.professor_person),
            capacity=30, day_of_week=self.offering.day_of_week,
            start_time=time(11, 0), end_time=time(12, 0),
            classroom=self.offering.classroom, is_active=True,
        )
        dropped_enrollment = Enrollment.objects.create(
            student=self.student, offering=dropped_offering, status=dropped_status,
        )
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=dropped_enrollment, score=Decimal("20.00"))

        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.put_json(
            reverse("grading:set-grade", args=[self.enrollment.pk]),
            {"score": "16.25"},
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.student.refresh_from_db()
        # The newly entered grade remains a draft and must not affect GPA.
        self.assertEqual(self.student.total_gpa, Decimal("10.00"))
        finalized = self.client.post(
            reverse("grading:finalize-grade", args=[self.enrollment.pk]),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(finalized.status_code, 200, finalized.content)
        self.student.refresh_from_db()
        self.assertEqual(self.student.total_gpa, Decimal("14.69"))
        self.assertEqual(self.student.passed_units, 4)
        self.assertEqual(finalized.json()["academic_metrics"]["total_gpa"], "14.69")
        self.assertEqual(finalized.json()["academic_metrics"]["passed_units"], 4)

    def test_dropping_a_graded_enrollment_recalculates_academic_metrics(self):
        from apps.core.enrollment.services import drop_enrollment
        from apps.core.grading.services import refresh_student_academic_metrics

        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.00"))
        refresh_student_academic_metrics(self.student.pk)
        self.student.refresh_from_db()
        self.assertEqual(self.student.passed_units, 3)

        dropped = drop_enrollment(self.student, self.enrollment.pk, now=timezone.now())

        self.assertEqual(dropped.status.code, "dropped")
        self.student.refresh_from_db()
        self.assertIsNone(self.student.total_gpa)
        self.assertEqual(self.student.passed_units, 0)

    def test_latest_blank_grade_does_not_resurrect_an_older_score_in_academic_metrics(self):
        from apps.core.grading.services import refresh_student_academic_metrics

        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("18.00"))
        Grade.objects.create(status=Grade.Status.DRAFT, enrollment=self.enrollment, score=None)

        updated = refresh_student_academic_metrics(self.student.pk)

        self.assertIsNone(updated.total_gpa)
        self.assertEqual(updated.passed_units, 0)

    def test_previous_term_gpa_is_preserved_when_local_history_has_no_completed_term(self):
        from apps.core.grading.services import refresh_student_academic_metrics

        self.student.previous_term_gpa = Decimal("16.25")
        self.student.save(update_fields=["previous_term_gpa"])
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.00"))

        updated = refresh_student_academic_metrics(self.student.pk)

        self.assertEqual(updated.previous_term_gpa, Decimal("16.25"))
        self.assertEqual(updated.max_allowed_units, 20)

    def test_previous_term_gpa_uses_latest_ended_fully_graded_term(self):
        past_term = Term.objects.create(
            term_code="GRD-PAST", semester=self.term.semester,
            academic_year="1404-1405", start_date=date.today() - timedelta(days=180),
            end_date=date.today() - timedelta(days=2),
            registration_start=timezone.now() - timedelta(days=190),
            registration_end=timezone.now() - timedelta(days=180),
            add_drop_start=timezone.now() - timedelta(days=185),
            add_drop_end=timezone.now() - timedelta(days=180),
            emergency_drop_start=timezone.now() - timedelta(days=175),
            emergency_drop_end=timezone.now() - timedelta(days=170),
            is_active=False,
        )
        past_lesson = Lesson.objects.create(
            lesson_code="GRD-L-PAST", title="درس ترم گذشته", theory_units=2,
            practical_units=0, department=self.department,
        )
        past_offering = CourseOffering.objects.create(
            lesson=past_lesson, term=past_term,
            teacher=Teacher.objects.get(person=self.professor_person),
            capacity=30, day_of_week=self.offering.day_of_week,
            start_time=time(12, 0), end_time=time(13, 0),
            classroom=self.offering.classroom, is_active=True,
        )
        past_enrollment = Enrollment.objects.create(
            student=self.student, offering=past_offering,
            status=Constant.objects.get(category="enrollment_status", code="registered"),
        )
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=past_enrollment, score=Decimal("18.00"))

        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.put_json(
            reverse("grading:set-grade", args=[self.enrollment.pk]),
            {"score": "16.00"},
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.student.refresh_from_db()
        self.assertEqual(self.student.previous_term_gpa, Decimal("18.00"))
        self.assertEqual(response.json()["academic_metrics"]["previous_term_gpa"], "18.00")

    def test_student_cannot_appeal_when_latest_grade_record_is_blank(self):
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.50"))
        Grade.objects.create(status=Grade.Status.DRAFT, enrollment=self.enrollment, score=None)
        self.authenticate_account(self.student_person, self.student_account)

        response = self.post_json(
            reverse("grading:create-appeal", args=[self.enrollment.pk]),
            {"appeal_reason": "می‌خواهم به نمره اعتراض کنم"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "grade_not_available")
        self.assertFalse(GradeAppeal.objects.filter(enrollment=self.enrollment).exists())

    def test_student_can_view_own_grades(self):
        Grade.objects.create(status=Grade.Status.FINALIZED,
            enrollment=self.enrollment,
            score=Decimal("17.50"),
        )
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.client.get(
            reverse("grading:my-grades")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(
            response.json()["results"][0]["score"],
            "17.50",
        )

    def test_approved_grade_appeal_updates_grade_and_recalculates_student_metrics(self):
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("11.00"))
        in_review, _ = Constant.objects.get_or_create(
            category="appeal_status", code="in_review", defaults={"label": "در حال بررسی"}
        )
        approved, _ = Constant.objects.get_or_create(
            category="appeal_status", code="approved", defaults={"label": "تأیید"}
        )
        status_change, _ = Constant.objects.get_or_create(
            category="change_type", code="status_change", defaults={"label": "تغییر وضعیت"}
        )
        appeal = GradeAppeal.objects.create(
            enrollment=self.enrollment, appeal_reason="اعتراض آزمایشی",
            appeal_date=timezone.now(), appeal_status=self.appeal_submitted,
        )
        self.authenticate_account(self.professor_person, self.professor_account)
        url = reverse("requests:review", args=["grade-appeal", appeal.pk])

        reviewing = self.post_json(url, {"target_status": "in_review"})
        self.assertEqual(reviewing.status_code, 200, reviewing.content)
        appeal.refresh_from_db()
        self.assertEqual(appeal.appeal_status_id, in_review.pk)

        missing_score = self.post_json(url, {"target_status": "approved"})
        self.assertEqual(missing_score.status_code, 400)
        self.assertEqual(missing_score.json()["error"]["code"], "final_score_required")
        appeal.refresh_from_db()
        self.assertEqual(appeal.appeal_status_id, in_review.pk)

        professor_cannot_approve = self.post_json(
            url, {"target_status": "approved", "final_score": "18.75"}
        )
        self.assertEqual(professor_cannot_approve.status_code, 403)
        self.assertEqual(
            professor_cannot_approve.json()["error"]["code"],
            "grade_finalization_permission_required",
        )

        education_role, _ = Role.objects.get_or_create(role_name="education_officer")
        education_account = UserAccount.objects.create(
            person=self.professor_person, role=education_role,
            username="grading-education-reviewer", password="not-used",
        )
        self.authenticate_account(self.professor_person, education_account)
        with self.captureOnCommitCallbacks(execute=True):
            approved_response = self.post_json(
                url, {"target_status": "approved", "final_score": "18.75"}
            )
        self.assertEqual(approved_response.status_code, 200, approved_response.content)
        appeal.refresh_from_db()
        grade = Grade.objects.get(enrollment=self.enrollment)
        self.student.refresh_from_db()
        self.assertEqual(appeal.appeal_status_id, approved.pk)
        self.assertEqual(grade.score, Decimal("18.75"))
        self.assertEqual(self.student.total_gpa, Decimal("18.75"))
        self.assertEqual(self.student.passed_units, 3)
        grade_notice = Notification.objects.get(
            user=self.student_account,
            notification_type=self.grade_notification_type,
        )
        self.assertEqual(grade_notice.title, "اصلاح نمره نهایی")
        self.assertIn("18.75", grade_notice.message)
        log = self.student.educational_change_logs.latest("log_id")
        self.assertEqual(log.change_type_id, status_change.pk)
        self.assertEqual(log.changed_by_id, education_account.pk)
        self.assertIn("18.75", log.description)

    def test_student_transcript_excludes_dropped_enrollments_and_includes_academic_metrics(self):
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("19.00"))
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.50"))
        dropped_status, _ = Constant.objects.get_or_create(
            category="enrollment_status", code="dropped", defaults={"label": "حذف‌شده"}
        )
        dropped_lesson = Lesson.objects.create(
            lesson_code="GRD-L-DROP", title="درس حذف‌شده در کارنامه", theory_units=3,
            practical_units=0, department=self.department,
        )
        dropped_offering = CourseOffering.objects.create(
            lesson=dropped_lesson, term=self.term,
            teacher=Teacher.objects.get(person=self.professor_person),
            capacity=30, day_of_week=self.offering.day_of_week,
            start_time=time(10, 0), end_time=time(11, 0),
            classroom=self.offering.classroom, is_active=True,
        )
        dropped_enrollment = Enrollment.objects.create(
            student=self.student, offering=dropped_offering, status=dropped_status,
        )
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=dropped_enrollment, score=Decimal("19.00"))
        self.student.total_gpa = Decimal("17.50")
        self.student.passed_units = 3
        self.student.save(update_fields=["total_gpa", "passed_units"])

        self.authenticate_account(self.student_person, self.student_account)
        response = self.client.get(reverse("grading:my-grades"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["results"][0]["result"], "passed")
        self.assertEqual(response.json()["results"][0]["credits"], 3)
        self.assertEqual(response.json()["academic_summary"]["total_gpa"], "17.50")
        self.assertEqual(response.json()["academic_summary"]["passed_units"], 3)
        self.assertEqual(len(response.json()["terms"]), 1)
        self.assertEqual(response.json()["terms"][0]["term_code"], self.term.term_code)
        self.assertEqual(response.json()["terms"][0]["gpa"], "17.50")
        self.assertEqual(response.json()["terms"][0]["passed_units"], 3)

    def test_recalculate_academic_metrics_command_defaults_to_read_only_dry_run(self):
        from io import StringIO
        from django.core.management import call_command

        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.50"))
        output = StringIO()
        call_command("recalculate_academic_metrics", student_code=self.student.student_code, stdout=output)
        self.student.refresh_from_db()
        self.assertIsNone(self.student.total_gpa)
        self.assertIn("فقط بررسی شد", output.getvalue())
        self.assertIn("total_gpa=None -> 17.50", output.getvalue())

    def test_recalculate_academic_metrics_command_apply_persists_only_target_student(self):
        from io import StringIO
        from django.core.management import call_command

        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("17.50"))
        output = StringIO()
        call_command(
            "recalculate_academic_metrics", student_code=self.student.student_code,
            apply=True, stdout=output,
        )
        self.student.refresh_from_db()
        self.assertEqual(self.student.total_gpa, Decimal("17.50"))
        self.assertEqual(self.student.passed_units, 3)
        self.assertIn("اعمال شد", output.getvalue())
        self.assertIn("دانشجویان نیازمند اصلاح: 1", output.getvalue())

    def test_recalculate_academic_metrics_command_rejects_unknown_student_code(self):
        from django.core.management import call_command, CommandError
        from io import StringIO

        with self.assertRaises(CommandError):
            call_command(
                "recalculate_academic_metrics", student_code="UNKNOWN-STUDENT",
                stdout=StringIO(),
            )

    def test_offering_grade_list_returns_latest_legacy_grade_row(self):
        Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("12.00"))
        latest = Grade.objects.create(status=Grade.Status.FINALIZED, enrollment=self.enrollment, score=Decimal("18.75"))
        self.authenticate_account(self.professor_person, self.professor_account)

        response = self.client.get(
            reverse("grading:offering-grades", args=[self.offering.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(
            response.json()["results"][0]["grade"]["id"],
            latest.pk,
        )
        self.assertEqual(
            response.json()["results"][0]["grade"]["score"],
            "18.75",
        )

    def test_professor_can_create_and_update_grade_without_duplicates(self):
        self.authenticate_account(
            self.professor_person,
            self.professor_account,
        )
        url = reverse(
            "grading:set-grade",
            args=[self.enrollment.pk],
        )

        first = self.put_json(url, {"score": "16.25"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(Grade.objects.filter(
            enrollment=self.enrollment
        ).count(), 1)

        second = self.put_json(url, {"score": "18.50"})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(Grade.objects.filter(
            enrollment=self.enrollment
        ).count(), 1)

        grade = Grade.objects.get(enrollment=self.enrollment)
        self.assertEqual(grade.score, Decimal("18.50"))
        events = SecurityAuditEvent.objects.filter(event_type="grade_saved")
        self.assertEqual(events.count(), 2)
        self.assertEqual(events.latest("pk").metadata["enrollment_id"], self.enrollment.pk)
        self.assertEqual(events.latest("pk").metadata["grade_id"], grade.pk)

    def test_professor_cannot_grade_students_outside_their_official_roster(self):
        # FUAD10: grade entry is restricted to active enrollments in the assigned professor's offering.
        other_person = self.make_person("other-grading-professor", "9811000003")
        other_teacher = Teacher.objects.create(
            person=other_person, teacher_code="GRD-T-002",
            department=self.department, hire_date=date(2016, 9, 1),
        )
        other_lesson = Lesson.objects.create(
            lesson_code="GRD-L-002", title="درس گروه دیگر",
            theory_units=2, practical_units=0, department=self.department,
        )
        other_offering = CourseOffering.objects.create(
            lesson=other_lesson, term=self.term, teacher=other_teacher,
            capacity=30, day_of_week=self.offering.day_of_week,
            start_time=time(10, 0), end_time=time(12, 0),
            classroom=self.offering.classroom, is_active=True,
        )
        other_enrollment = Enrollment.objects.create(
            student=self.student, offering=other_offering,
            status=self.enrollment.status,
        )
        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.put_json(
            reverse("grading:set-grade", args=[other_enrollment.pk]),
            {"score": "18.00"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Grade.objects.filter(enrollment=other_enrollment).exists())

    def test_draft_grade_is_hidden_from_student_until_professor_finalizes_it(self):
        self.authenticate_account(self.professor_person, self.professor_account)
        saved = self.put_json(
            reverse("grading:set-grade", args=[self.enrollment.pk]),
            {"score": "16.75"},
        )
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(saved.json()["grade"]["status"], Grade.Status.DRAFT)

        self.authenticate_account(self.student_person, self.student_account)
        hidden = self.client.get(reverse("grading:my-grades"))
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual(hidden.json()["count"], 0)

        self.authenticate_account(self.professor_person, self.professor_account)
        with self.captureOnCommitCallbacks(execute=True):
            finalized = self.client.post(
                reverse("grading:finalize-grade", args=[self.enrollment.pk]),
                data="{}",
                content_type="application/json",
            )
        self.assertEqual(finalized.status_code, 200, finalized.content)
        self.assertEqual(finalized.json()["grade"]["status"], Grade.Status.FINALIZED)
        self.assertIsNotNone(finalized.json()["grade"]["finalized_at"])

        self.authenticate_account(self.student_person, self.student_account)
        visible = self.client.get(reverse("grading:my-grades"))
        self.assertEqual(visible.status_code, 200)
        self.assertEqual(visible.json()["count"], 1)
        self.assertEqual(visible.json()["results"][0]["score"], "16.75")
        self.assertEqual(
            SecurityAuditEvent.objects.filter(event_type="grade_finalized").count(),
            1,
        )
        notification = Notification.objects.get(
            user=self.student_account,
            notification_type=self.grade_notification_type,
        )
        self.assertEqual(notification.title, "نمره نهایی شد")
        self.assertIn("16.75", notification.message)

        # Retrying the finalization endpoint must not send a duplicate notice.
        self.authenticate_account(self.professor_person, self.professor_account)
        retry = self.client.post(
            reverse("grading:finalize-grade", args=[self.enrollment.pk]),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(
            Notification.objects.filter(
                user=self.student_account,
                notification_type=self.grade_notification_type,
            ).count(),
            1,
        )

    def test_professor_cannot_edit_a_finalized_grade(self):
        Grade.objects.create(
            enrollment=self.enrollment,
            score=Decimal("17.00"),
            status=Grade.Status.FINALIZED,
        )
        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.put_json(
            reverse("grading:set-grade", args=[self.enrollment.pk]),
            {"score": "18.00"},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "grade_already_finalized")
        self.assertEqual(
            Grade.objects.filter(enrollment=self.enrollment).latest("pk").score,
            Decimal("17.00"),
        )

    def test_education_officer_can_override_final_grade_with_reason_and_audit(self):
        education_role, _ = Role.objects.get_or_create(role_name="education_officer")
        education_account = UserAccount.objects.create(
            person=self.professor_person,
            role=education_role,
            username="grading-override-officer",
            password="not-used",
        )
        grade = Grade.objects.create(
            enrollment=self.enrollment,
            score=Decimal("15.00"),
            status=Grade.Status.FINALIZED,
        )
        self.authenticate_account(self.professor_person, education_account)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.put_json(
                reverse("grading:override-final-grade", args=[self.enrollment.pk]),
                {"score": "18.25", "reason": "اصلاح پس از بررسی مستندات"},
            )
        self.assertEqual(response.status_code, 200, response.content)
        grade.refresh_from_db()
        self.assertEqual(grade.score, Decimal("18.25"))
        self.assertEqual(grade.finalized_by_id, education_account.pk)
        event = SecurityAuditEvent.objects.get(event_type="grade_overridden")
        self.assertEqual(event.account_id, education_account.pk)
        self.assertEqual(event.metadata["grade_id"], grade.pk)
        self.assertEqual(event.metadata["reason"], "اصلاح پس از بررسی مستندات")
        notification = Notification.objects.get(
            user=self.student_account,
            notification_type=self.grade_notification_type,
        )
        self.assertEqual(notification.title, "اصلاح نمره نهایی")
        self.assertIn("18.25", notification.message)

    def test_student_cannot_finalize_a_grade(self):
        self.authenticate_account(self.student_person, self.student_account)
        response = self.client.post(
            reverse("grading:finalize-grade", args=[self.enrollment.pk]),
            data="{}",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_professor_cannot_submit_invalid_grade(self):
        self.authenticate_account(
            self.professor_person,
            self.professor_account,
        )
        url = reverse(
            "grading:set-grade",
            args=[self.enrollment.pk],
        )

        for invalid_score in ("-1", "20.01", "abc", True):
            response = self.put_json(
                url,
                {"score": invalid_score},
            )
            self.assertEqual(response.status_code, 400)

        self.assertEqual(Grade.objects.count(), 0)

    def test_student_cannot_access_professor_grade_endpoint(self):
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.put_json(
            reverse(
                "grading:set-grade",
                args=[self.enrollment.pk],
            ),
            {"score": "18"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Grade.objects.count(), 0)

    def test_student_cannot_submit_appeal_before_grade_is_published(self):
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.post_json(
            reverse(
                "grading:create-appeal",
                args=[self.enrollment.pk],
            ),
            {"appeal_reason": "درخواست بررسی مجدد نمره"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["error"]["code"],
            "grade_not_available",
        )
        self.assertEqual(GradeAppeal.objects.count(), 0)

    def test_student_cannot_appeal_a_draft_grade_even_when_score_exists(self):
        Grade.objects.create(
            enrollment=self.enrollment,
            score=Decimal("17.50"),
            status=Grade.Status.DRAFT,
        )
        self.authenticate_account(self.student_person, self.student_account)
        response = self.post_json(
            reverse("grading:create-appeal", args=[self.enrollment.pk]),
            {"appeal_reason": "اعتراض پیش از نهایی‌سازی"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "grade_not_available")
        self.assertFalse(GradeAppeal.objects.filter(enrollment=self.enrollment).exists())

    def test_student_can_submit_appeal_after_grade_is_published(self):
        Grade.objects.create(status=Grade.Status.FINALIZED,
            enrollment=self.enrollment,
            score=Decimal("12.00"),
        )
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.post_json(
            reverse(
                "grading:create-appeal",
                args=[self.enrollment.pk],
            ),
            {"appeal_reason": "لطفاً نمره را دوباره بررسی کنید."},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(GradeAppeal.objects.count(), 1)

        appeal = GradeAppeal.objects.get()
        self.assertEqual(appeal.appeal_status.code, "submitted")

    def test_student_cannot_submit_empty_appeal_reason(self):
        Grade.objects.create(status=Grade.Status.FINALIZED,
            enrollment=self.enrollment,
            score=Decimal("12.00"),
        )
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.post_json(
            reverse(
                "grading:create-appeal",
                args=[self.enrollment.pk],
            ),
            {"appeal_reason": "   "},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(GradeAppeal.objects.count(), 0)

    def test_student_can_submit_teacher_survey_once(self):
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )
        url = reverse(
            "grading:create-survey",
            args=[self.enrollment.pk],
        )
        payload = {
            "overall_rating": 5,
            "teaching_quality": 4,
            "behavior": 5,
            "comment": "تدریس بسیار خوب بود.",
        }

        first = self.post_json(url, payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(TeacherSurvey.objects.count(), 1)

        second = self.post_json(url, payload)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(TeacherSurvey.objects.count(), 1)

    def test_student_cannot_submit_invalid_teacher_survey_rating(self):
        self.authenticate_account(
            self.student_person,
            self.student_account,
        )

        response = self.post_json(
            reverse(
                "grading:create-survey",
                args=[self.enrollment.pk],
            ),
            {"overall_rating": 6},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(TeacherSurvey.objects.count(), 0)

    def test_anonymous_user_cannot_view_grades(self):
        response = self.client.get(
            reverse("grading:my-grades")
        )

        self.assertEqual(response.status_code, 401)


    def test_professor_can_view_only_own_grade_appeal_queue(self):
        appeal = GradeAppeal.objects.create(enrollment=self.enrollment, appeal_reason="بررسی مجدد", appeal_date=timezone.now(), appeal_status=self.appeal_submitted)
        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.client.get(reverse("grading:appeal-review-queue"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(response.json()["appeals"][0]["id"], appeal.pk)
        self.assertIn("/api/requests/grade-appeal/", response.json()["decision_endpoint"])

    def test_student_cannot_access_grade_appeal_review_queue(self):
        self.authenticate_account(self.student_person, self.student_account)
        response = self.client.get(reverse("grading:appeal-review-queue"))
        self.assertEqual(response.status_code, 403)

    def test_teacher_survey_summary_suppresses_groups_with_fewer_than_five_responses(self):
        TeacherSurvey.objects.create(enrollment=self.enrollment, overall_rating=5, teaching_quality=5, behavior=5)
        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.client.get(reverse("grading:teacher-survey-summary"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["minimum_responses"], 5)
        self.assertTrue(response.json()["results"][0]["suppressed"])
        self.assertIsNone(response.json()["results"][0]["average_overall"])

    def test_teacher_survey_summary_reveals_aggregate_after_five_responses(self):
        for rating in (1, 2, 3, 4, 5):
            TeacherSurvey.objects.create(enrollment=self.enrollment, overall_rating=rating, teaching_quality=rating, behavior=rating)
        self.authenticate_account(self.professor_person, self.professor_account)
        response = self.client.get(reverse("grading:teacher-survey-summary"))
        self.assertEqual(response.status_code, 200)
        result = response.json()["results"][0]
        self.assertFalse(result["suppressed"])
        self.assertEqual(result["response_count"], 5)
        self.assertEqual(result["average_overall"], 3.0)

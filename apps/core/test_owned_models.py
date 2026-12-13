from datetime import date
from datetime import time, timedelta
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from django.db.models.deletion import ProtectedError

from apps.core.models import (
    Attendance, Classroom, Constant, CourseOffering, Department, Enrollment,
    Faculty, Field, Lesson, Person, Role, Student, Teacher, Term, UserAccount,
    ScholarshipApplication, CounselingAppointment, Proposal,
)


class OwnedModelsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        educational_level, _ = Constant.objects.get_or_create(
            category="educational_level",
            code="bachelor",
            defaults={"label": "Bachelor"},
        )
        student_status, _ = Constant.objects.get_or_create(
            category="student_status",
            code="active",
            defaults={"label": "Active"},
        )

        faculty = Faculty.objects.create(
            faculty_name="Test Faculty",
            faculty_code="OMT",
        )
        department = Department.objects.create(
            faculty=faculty,
            department_name="Test Department",
            department_code="OMT",
        )
        field = Field.objects.create(
            department=department,
            field_name="Test Field",
            field_code="OMT",
        )

        student_person = Person.objects.create_user(
            username="owned-model-student",
            password="TestPassword@123",
            first_name="Test",
            last_name="Student",
            email="owned-student@example.com",
            national_id="0099000001",
            birth_date=date(2001, 1, 1),
            birth_place="Tehran",
        )
        cls.student = Student.objects.create(
            person=student_person,
            student_code="OMT-S-001",
            educational_level=educational_level,
            field=field,
            application_date=date(2022, 9, 23),
            status=student_status,
        )

        teacher_person = Person.objects.create_user(
            username="owned-model-teacher",
            password="TestPassword@123",
            first_name="Test",
            last_name="Teacher",
            email="owned-teacher@example.com",
            national_id="0099000002",
            birth_date=date(1980, 1, 1),
            birth_place="Tehran",
        )
        cls.teacher = Teacher.objects.create(
            person=teacher_person,
            teacher_code="OMT-T-001",
            department=department,
            hire_date=date(2015, 9, 1),
        )

    def test_scholarship_creation_sets_submission_time(self):
        before = timezone.now()
        application = ScholarshipApplication.objects.create(
            scholarship_applicant=self.student,
            scholarship_type="Test scholarship",
            scholarship_reason="Test reason",
        )
        after = timezone.now()

        self.assertIsNotNone(application.scholarship_submitted_at)
        self.assertLessEqual(before, application.scholarship_submitted_at)
        self.assertLessEqual(application.scholarship_submitted_at, after)

    def test_proposal_creation_sets_submission_time(self):
        before = timezone.now()
        proposal = Proposal.objects.create(
            proposal_student_link=self.student,
            proposal_title="Test proposal",
            proposal_description="Test description",
        )
        after = timezone.now()

        self.assertIsNotNone(proposal.proposal_submitted_at)
        self.assertLessEqual(before, proposal.proposal_submitted_at)
        self.assertLessEqual(proposal.proposal_submitted_at, after)

    def test_counseling_can_have_empty_description(self):
        appointment = CounselingAppointment.objects.create(
            counseling_student_link=self.student,
            counseling_teacher_link=self.teacher,
            counseling_date=timezone.now(),
            counseling_topic="Test topic",
            counseling_description="",
        )

        self.assertEqual(appointment.counseling_description, "")

    def test_student_cannot_be_deleted_while_requests_exist(self):
        ScholarshipApplication.objects.create(
            scholarship_applicant=self.student,
            scholarship_type="Test",
            scholarship_reason="Test",
        )
        with self.assertRaises(ProtectedError):
            self.student.delete()

    def test_teacher_cannot_be_deleted_while_appointments_exist(self):
        CounselingAppointment.objects.create(
            counseling_student_link=self.student,
            counseling_teacher_link=self.teacher,
            counseling_date=timezone.now(),
            counseling_topic="Test topic",
        )
        with self.assertRaises(ProtectedError):
            self.teacher.delete()


class AryanOwnedModelFixtures:
    """Shared real database fixtures for CourseOffering and Attendance tests."""

    @classmethod
    def setUpTestData(cls):
        cls.constants = {}
        for category, code, label in (
            ("educational_level", "bachelor", "Bachelor"),
            ("student_status", "active", "Active"),
            ("enrollment_status", "registered", "Registered"),
            ("enrollment_status", "dropped", "Dropped"),
            ("enrollment_status", "cancelled", "Cancelled"),
            ("enrollment_status", "canceled", "Canceled"),
            ("attendance_status", "present", "Present"),
            ("attendance_status", "absent", "Absent"),
            ("day_of_week", "monday", "Monday"),
            ("semester", "mehr", "Mehr"),
        ):
            cls.constants[(category, code)] = Constant.objects.get_or_create(
                category=category,
                code=code,
                defaults={"label": label},
            )[0]

        faculty = Faculty.objects.create(
            faculty_name="Aryan Test Faculty",
            faculty_code="ARI",
        )
        cls.department = Department.objects.create(
            faculty=faculty,
            department_name="Aryan Test Department",
            department_code="ARI",
        )
        field = Field.objects.create(
            department=cls.department,
            field_name="Aryan Test Field",
            field_code="ARI",
        )

        cls.students = []
        for number in range(1, 6):
            person = Person.objects.create_user(
                username=f"aryan-owned-student-{number}",
                password="TestPassword@123",
                first_name="Test",
                last_name=f"Student {number}",
                email=f"aryan-owned-student-{number}@example.com",
                national_id=str(9900000000 + number),
                birth_date=date(2001, 1, 1),
                birth_place="Tehran",
            )
            cls.students.append(Student.objects.create(
                person=person,
                student_code=f"ARI-S-{number:03}",
                educational_level=cls.constant("educational_level", "bachelor"),
                field=field,
                application_date=date(2022, 9, 23),
                status=cls.constant("student_status", "active"),
            ))

        teacher_person = Person.objects.create_user(
            username="aryan-owned-teacher",
            password="TestPassword@123",
            first_name="Test",
            last_name="Teacher",
            email="aryan-owned-teacher@example.com",
            national_id="9900000100",
            birth_date=date(1980, 1, 1),
            birth_place="Tehran",
        )
        cls.teacher = Teacher.objects.create(
            person=teacher_person,
            teacher_code="ARI-T-001",
            department=cls.department,
            hire_date=date(2015, 9, 1),
        )

        now = timezone.now()
        today = date.today()
        cls.term = Term.objects.create(
            term_code="ARI-1405-1",
            semester=cls.constant("semester", "mehr"),
            academic_year="1405-1406",
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=150),
            registration_start=now - timedelta(days=1),
            registration_end=now + timedelta(days=1),
            add_drop_start=now + timedelta(days=2),
            add_drop_end=now + timedelta(days=3),
            emergency_drop_start=now + timedelta(days=4),
            emergency_drop_end=now + timedelta(days=5),
            is_active=True,
        )
        cls.offering = cls.create_offering(
            lesson_code="ARI-L-BASE",
            capacity=5,
            start_time=time(8, 0),
            end_time=time(9, 30),
            day_of_week=cls.constant("day_of_week", "monday"),
        )

        recorder_person = Person.objects.create_user(
            username="aryan-owned-recorder",
            password="TestPassword@123",
            first_name="Test",
            last_name="Recorder",
            email="aryan-owned-recorder@example.com",
            national_id="9900000101",
            birth_date=date(1980, 1, 1),
            birth_place="Tehran",
        )
        recorder_role = Role.objects.create(role_name="Aryan test attendance recorder")
        cls.recorder = UserAccount.objects.create(
            person=recorder_person,
            role=recorder_role,
            username="aryan-owned-recorder-account",
            password="unused",
        )

    @classmethod
    def constant(cls, category, code):
        return cls.constants[(category, code)]

    @classmethod
    def create_offering(
        cls,
        *,
        lesson_code,
        capacity=5,
        start_time=time(10, 0),
        end_time=time(11, 0),
        day_of_week=None,
        exam_date=None,
        exam_time=None,
    ):
        lesson = Lesson.objects.create(
            lesson_code=lesson_code,
            title=f"Test lesson {lesson_code}",
            theory_units=2,
            practical_units=0,
            department=cls.department,
        )
        room = Classroom.objects.create(
            building_name="Test Building",
            room_number=lesson_code[-3:],
            capacity=30,
            classroom_type="lecture",
        )
        return CourseOffering.objects.create(
            lesson=lesson,
            term=cls.term,
            teacher=cls.teacher,
            capacity=capacity,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            classroom=room,
            exam_date=exam_date,
            exam_time=exam_time,
        )

    @classmethod
    def create_enrollment(cls, student_number, *, status_code="registered", offering=None):
        status = cls.constant("enrollment_status", status_code) if status_code else None
        return Enrollment.objects.create(
            student=cls.students[student_number - 1],
            offering=offering or cls.offering,
            status=status,
        )


class CourseOfferingTests(AryanOwnedModelFixtures, TestCase):
    """Two scenarios, three cases each, for the weekly and exam offering model."""

    # Scenario CO-S1: weekly schedule duration and remaining-seat calculation.
    def test_tc_co_01_duration_comes_from_weekly_start_and_end(self):
        self.assertEqual(self.offering.duration_minutes, 90)

    def test_tc_co_02_remaining_capacity_ignores_dropped_and_cancelled_enrollments(self):
        for number, status in enumerate(("registered", None, "dropped", "cancelled", "canceled"), start=1):
            self.create_enrollment(number, status_code=status)

        self.assertEqual(self.offering.remaining_capacity, 3)

    def test_tc_co_03_remaining_capacity_never_goes_below_zero(self):
        offering = self.create_offering(
            lesson_code="ARI-L-OVER",
            capacity=1,
        )
        self.create_enrollment(1, offering=offering)
        self.create_enrollment(2, offering=offering)

        self.assertEqual(offering.remaining_capacity, 0)

    # Scenario CO-S2: database guards for class and exam schedule data.
    def test_tc_co_04_capacity_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            self.create_offering(lesson_code="ARI-L-CAP0", capacity=0)

    def test_tc_co_05_class_end_must_be_after_class_start(self):
        with self.assertRaises(IntegrityError):
            self.create_offering(
                lesson_code="ARI-L-TIME",
                start_time=time(10, 0),
                end_time=time(10, 0),
            )

    def test_tc_co_06_exam_date_and_time_must_be_supplied_together(self):
        with self.assertRaises(IntegrityError):
            self.create_offering(
                lesson_code="ARI-L-EXAM",
                exam_date=date(2027, 1, 10),
                exam_time=None,
            )


class AttendanceTests(AryanOwnedModelFixtures, TestCase):
    """Two scenarios, three cases each, for student attendance reporting data."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.enrollment = Enrollment.objects.create(
            student=cls.students[0],
            offering=cls.offering,
            status=cls.constant("enrollment_status", "registered"),
        )

    def create_attendance(self, **overrides):
        values = {
            "enrollment": self.enrollment,
            "session_number": 1,
            "session_date": date(2026, 12, 1),
            "attendance_status": self.constant("attendance_status", "present"),
            "attendance_time": time(9, 5),
            "description": "Present for the lesson",
            "recorded_by": self.recorder,
        }
        values.update(overrides)
        return Attendance.objects.create(**values)

    # Scenario AT-S1: a session record can be read with its report fields.
    def test_tc_at_01_session_record_persists_report_fields(self):
        attendance = self.create_attendance()
        attendance.refresh_from_db()

        self.assertEqual(attendance.enrollment_id, self.enrollment.pk)
        self.assertEqual(attendance.session_number, 1)
        self.assertEqual(attendance.session_date, date(2026, 12, 1))
        self.assertEqual(attendance.attendance_status.code, "present")
        self.assertEqual(attendance.attendance_time, time(9, 5))
        self.assertEqual(attendance.description, "Present for the lesson")
        self.assertEqual(attendance.recorded_by_id, self.recorder.pk)

    def test_tc_at_02_absence_status_is_preserved_in_report_data(self):
        attendance = self.create_attendance(
            attendance_status=self.constant("attendance_status", "absent"),
        )

        self.assertEqual(attendance.attendance_status.code, "absent")

    def test_tc_at_03_attendance_status_can_be_unspecified(self):
        attendance = self.create_attendance(attendance_status=None)

        self.assertIsNone(attendance.attendance_status)

    # Scenario AT-S2: record lifecycle and referential integrity.
    def test_tc_at_04_session_record_gets_creation_timestamp(self):
        before = timezone.now()
        attendance = self.create_attendance()
        after = timezone.now()

        self.assertLessEqual(before, attendance.created_at)
        self.assertLessEqual(attendance.created_at, after)

    def test_tc_at_05_attendance_is_removed_when_enrollment_is_deleted(self):
        attendance = self.create_attendance()

        self.enrollment.delete()

        self.assertFalse(Attendance.objects.filter(pk=attendance.pk).exists())

    def test_tc_at_06_used_attendance_status_cannot_be_deleted(self):
        attendance = self.create_attendance()

        with self.assertRaises(ProtectedError):
            attendance.attendance_status.delete()

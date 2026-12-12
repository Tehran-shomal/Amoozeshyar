from datetime import date
from django.test import TestCase
from django.utils import timezone
from django.db.models.deletion import ProtectedError

from apps.core.models import (
    Constant, Faculty, Department, Field, Person,
    Student, Teacher, ScholarshipApplication,
    CounselingAppointment, Proposal,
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

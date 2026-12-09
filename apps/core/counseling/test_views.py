import json
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Constant, CounselingAppointment, Department, Faculty, Field, Person, Student, Teacher


class CounselingAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        level = Constant.objects.create(category="educational_level", code="bachelor", label="کارشناسی")
        active = Constant.objects.create(category="student_status", code="active", label="فعال")
        cls.scheduled = Constant.objects.create(category="counseling_status", code="scheduled", label="زمان‌بندی‌شده")
        faculty = Faculty.objects.create(faculty_name="دانشکده مشاوره", faculty_code="COA")
        department = Department.objects.create(faculty=faculty, department_name="گروه مشاوره", department_code="COA")
        field = Field.objects.create(department=department, field_name="رشته مشاوره", field_code="COA")
        cls.person = Person.objects.create_user(username="counsel-student", password="Test@123456", first_name="دانشجو", last_name="اول", email="counsel@example.com", national_id="9914000001", birth_date=date(2000, 1, 1), birth_place="تهران")
        cls.student = Student.objects.create(person=cls.person, student_code="COA-001", educational_level=level, field=field, application_date=date(2022, 9, 1), status=active)
        teacher_person = Person.objects.create_user(username="counsel-teacher", password="Test@123456", first_name="استاد", last_name="مشاور", email="teacher-counsel@example.com", national_id="9914000002", birth_date=date(1980, 1, 1), birth_place="تهران")
        cls.teacher = Teacher.objects.create(person=teacher_person, teacher_code="COA-T01", department=department, hire_date=date(2010, 1, 1))

    def post_json(self, url, payload):
        return self.client.post(url, data=json.dumps(payload), content_type="application/json")

    def test_anonymous_access_is_rejected(self):
        self.assertEqual(self.client.get(reverse("counseling:teachers")).status_code, 401)

    def test_student_can_list_teachers_and_create_appointment(self):
        self.client.force_login(self.person)
        self.assertEqual(len(self.client.get(reverse("counseling:teachers")).json()["teachers"]), 1)
        future = (timezone.now() + timedelta(days=3)).isoformat()
        response = self.post_json(reverse("counseling:create"), {"teacher_id": self.teacher.pk, "date": future, "topic": "مشاوره تحصیلی"})
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(CounselingAppointment.objects.count(), 1)

    def test_student_cannot_read_another_students_appointment(self):
        other_person = Person.objects.create_user(username="counsel-other", password="Test@123456", first_name="دانشجو", last_name="دیگر", email="counsel2@example.com", national_id="9914000003", birth_date=date(2000, 2, 1), birth_place="تهران")
        other_student = Student.objects.create(person=other_person, student_code="COA-002", educational_level=self.student.educational_level, field=self.student.field, application_date=date(2022, 9, 1), status=self.student.status)
        item = CounselingAppointment.objects.create(counseling_student_link=other_student, counseling_teacher_link=self.teacher, counseling_date=timezone.now() + timedelta(days=5), counseling_topic="خصوصی", counseling_status=self.scheduled)
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("counseling:detail", args=[item.pk])).status_code, 404)

    def test_past_appointment_is_rejected(self):
        self.client.force_login(self.person)
        past = (timezone.now() - timedelta(days=1)).isoformat()
        response = self.post_json(reverse("counseling:create"), {"teacher_id": self.teacher.pk, "date": past, "topic": "مشاوره"})
        self.assertEqual(response.status_code, 400)

    def test_creation_rejects_client_supplied_student_or_status(self):
        self.client.force_login(self.person)
        future = (timezone.now() + timedelta(days=3)).isoformat()
        response = self.post_json(reverse("counseling:create"), {
            "teacher_id": self.teacher.pk, "date": future, "topic": "مشاوره",
            "student_id": 9999, "counseling_status": "approved",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CounselingAppointment.objects.count(), 0)


    def test_teacher_can_list_assigned_appointments(self):
        item = CounselingAppointment.objects.create(counseling_student_link=self.student, counseling_teacher_link=self.teacher, counseling_date=timezone.now() + timedelta(days=2), counseling_topic="پیگیری", counseling_status=self.scheduled)
        self.client.force_login(self.teacher.person)
        response = self.client.get(reverse("counseling:assigned"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()["appointments"]], [item.pk])

    def test_student_cannot_access_assigned_appointments(self):
        self.client.force_login(self.person)
        self.assertEqual(self.client.get(reverse("counseling:assigned")).status_code, 403)

    def test_teacher_can_complete_past_appointment(self):
        completed = Constant.objects.create(category="counseling_status", code="completed", label="انجام شده")
        item = CounselingAppointment.objects.create(counseling_student_link=self.student, counseling_teacher_link=self.teacher, counseling_date=timezone.now() - timedelta(days=1), counseling_topic="پیگیری", counseling_status=self.scheduled)
        self.client.force_login(self.teacher.person)
        response = self.client.post(reverse("counseling:status", args=[item.pk]), data=json.dumps({"status_code": "completed"}), content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.counseling_status, completed)

    def test_future_appointment_cannot_be_completed(self):
        Constant.objects.create(category="counseling_status", code="completed", label="انجام شده")
        item = CounselingAppointment.objects.create(counseling_student_link=self.student, counseling_teacher_link=self.teacher, counseling_date=timezone.now() + timedelta(days=2), counseling_topic="پیگیری", counseling_status=self.scheduled)
        self.client.force_login(self.teacher.person)
        response = self.client.post(reverse("counseling:status", args=[item.pk]), data=json.dumps({"status_code": "completed"}), content_type="application/json")
        self.assertEqual(response.status_code, 409)

    def test_teacher_cannot_change_another_teachers_appointment(self):
        other = Person.objects.create_user(username="counsel-other-faculty", first_name="استاد", last_name="دیگر", email="other-faculty@example.com", national_id="9914000004", birth_date=date(1980, 1, 1), birth_place="تهران")
        other_teacher = Teacher.objects.create(person=other, teacher_code="COA-T02", department=self.teacher.department, hire_date=date(2012, 1, 1))
        item = CounselingAppointment.objects.create(counseling_student_link=self.student, counseling_teacher_link=other_teacher, counseling_date=timezone.now() + timedelta(days=2), counseling_topic="خصوصی", counseling_status=self.scheduled)
        self.client.force_login(self.teacher.person)
        response = self.client.post(reverse("counseling:status", args=[item.pk]), data=json.dumps({"status_code": "cancelled"}), content_type="application/json")
        self.assertEqual(response.status_code, 404)

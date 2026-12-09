import importlib
import json
from datetime import date, time, timedelta

from django.test import TestCase
from django.utils import timezone

from apps.core.models import (
    AcademicManagementScope,
    Classroom,
    Constant,
    CourseOffering,
    Department,
    Faculty,
    Lesson,
    Person,
    Teacher,
    Term,
    Role,
    UserAccount,
)


class SchedulingFixtures(TestCase):
    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        semester = Constant.objects.create(
            category="semester",
            code="mehr",
            label="مهر",
        )
        cls.saturday = Constant.objects.create(
            category="day_of_week",
            code="saturday",
            label="شنبه",
        )
        cls.faculty = Faculty.objects.create(
            faculty_name="دانشکده زمان‌بندی",
            faculty_code="SCH",
        )
        cls.department = Department.objects.create(
            faculty=cls.faculty,
            department_name="گروه زمان‌بندی",
            department_code="SCH",
        )
        cls.active_term = Term.objects.create(
            term_code="S-14051",
            semester=semester,
            academic_year="1405-1406",
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=150),
            registration_start=now - timedelta(days=1),
            registration_end=now + timedelta(days=1),
            add_drop_start=now + timedelta(days=2),
            add_drop_end=now + timedelta(days=3),
            emergency_drop_start=now + timedelta(days=4),
            emergency_drop_end=now + timedelta(days=5),
            is_active=True,
        )
        cls.inactive_term = Term.objects.create(
            term_code="S-14041",
            semester=semester,
            academic_year="1404-1405",
            start_date=date.today() - timedelta(days=400),
            end_date=date.today() - timedelta(days=200),
            registration_start=now - timedelta(days=500),
            registration_end=now - timedelta(days=490),
            add_drop_start=now - timedelta(days=480),
            add_drop_end=now - timedelta(days=470),
            emergency_drop_start=now - timedelta(days=460),
            emergency_drop_end=now - timedelta(days=450),
            is_active=False,
        )
        cls.active_offering = cls.create_offering(
            "ACTIVE",
            cls.active_term,
            time(8, 0),
            True,
        )
        cls.inactive_offering = cls.create_offering(
            "INACTIVE",
            cls.active_term,
            time(10, 0),
            False,
        )
        cls.old_offering = cls.create_offering(
            "OLD",
            cls.inactive_term,
            time(12, 0),
            True,
        )

    @classmethod
    def create_offering(cls, suffix, term, start_time, active):
        lesson = Lesson.objects.create(
            lesson_code=f"SCH-{suffix}",
            title=f"درس {suffix}",
            theory_units=3,
            practical_units=0,
            department=cls.department,
        )
        teacher_person = Person.objects.create_user(
            username=f"teacher-{suffix.lower()}",
            password="Person@Password1",
            first_name="استاد",
            last_name=suffix,
            email=f"teacher-{suffix.lower()}@example.com",
            national_id=f"003{len(suffix):07}",
            birth_date=date(1980, 1, 1),
            birth_place="تهران",
        )
        teacher = Teacher.objects.create(
            person=teacher_person,
            teacher_code=f"T-{suffix}",
            department=cls.department,
            hire_date=date(2010, 9, 1),
        )
        classroom = Classroom.objects.create(
            building_name="ساختمان زمان‌بندی",
            room_number=f"R-{suffix}",
            capacity=30,
            classroom_type="کلاس",
        )
        return CourseOffering.objects.create(
            lesson=lesson,
            term=term,
            teacher=teacher,
            capacity=20,
            day_of_week=cls.saturday,
            start_time=start_time,
            end_time=time(start_time.hour + 1, 0),
            classroom=classroom,
            is_active=active,
        )


class SchedulingServiceTests(SchedulingFixtures):
    def service(self):
        try:
            return importlib.import_module("apps.core.scheduling.services")
        except ModuleNotFoundError:
            self.fail("apps.core.scheduling.services is not implemented")

    def test_active_term_and_offering_list_use_only_active_records(self):
        active_term = getattr(self.service(), "get_active_term", None)
        list_offerings = getattr(self.service(), "list_offerings", None)
        self.assertTrue(callable(active_term), "get_active_term is not implemented")
        self.assertTrue(callable(list_offerings), "list_offerings is not implemented")

        self.assertEqual(active_term().pk, self.active_term.pk)
        self.assertEqual(list(list_offerings()), [self.active_offering])


class SchedulingAPITests(SchedulingFixtures):
    def setUp(self):
        self.client.force_login(self.active_offering.teacher.person)

    def test_read_endpoints_require_an_authenticated_session(self):
        self.client.logout()

        for path in (
            "/api/scheduling/active-term/",
            "/api/scheduling/offerings/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assertEqual(response.status_code, 401)
                self.assertEqual(
                    response.json()["error"]["code"],
                    "authentication_required",
                )

    def test_active_term_endpoint_returns_safe_term_fields(self):
        response = self.client.get("/api/scheduling/active-term/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["term"],
            {
                "id": self.active_term.pk,
                "term_code": "S-14051",
                "academic_year": "1405-1406",
                "start_date": self.active_term.start_date.isoformat(),
                "end_date": self.active_term.end_date.isoformat(),
                "registration_open": True,
                "add_drop_open": False,
                "emergency_drop_open": False,
            },
        )

    def test_offerings_endpoint_returns_active_term_courses(self):
        # FUFP01: students can browse the active term's offered courses.
        response = self.client.get("/api/scheduling/offerings/")

        self.assertEqual(response.status_code, 200)
        payload = response.json()["offerings"]
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["id"], self.active_offering.pk)
        self.assertEqual(payload[0]["lesson_code"], "SCH-ACTIVE")
        self.assertEqual(payload[0]["remaining_capacity"], 20)

    def test_offerings_endpoint_can_read_a_selected_historical_term(self):
        response = self.client.get(
            "/api/scheduling/offerings/?term=S-14041"
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()["offerings"]
        self.assertEqual([item["id"] for item in payload], [self.old_offering.pk])

    def test_offerings_endpoint_rejects_unknown_term_codes(self):
        response = self.client.get("/api/scheduling/offerings/?term=missing")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "term_not_found")



class SchedulingManagementAPITests(SchedulingFixtures):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        def create_account(code, role_name):
            person = Person.objects.create_user(
                username=f"schedule-{code}", password="Test@Password123",
                first_name=code, last_name="Manager", email=f"schedule-{code}@example.com",
                national_id=f"77000000{len(code):02d}", birth_date=date(1980, 1, 1),
                birth_place="Test City",
            )
            role = Role.objects.create(role_name=role_name)
            account = UserAccount.objects.create(
                person=person, role=role, username=f"schedule-{code}-account", password="unused"
            )
            return person, account

        cls.admin_person, cls.admin_account = create_account("admin", "admin")
        cls.faculty_manager_person, cls.faculty_manager_account = create_account(
            "faculty-manager", "faculty_manager"
        )
        cls.department_manager_person, cls.department_manager_account = create_account(
            "department-manager", "department_manager"
        )
        cls.professor_person = cls.active_offering.teacher.person
        professor_role = Role.objects.create(role_name="professor")
        cls.professor_account = UserAccount.objects.create(
            person=cls.professor_person, role=professor_role,
            username="schedule-professor-account", password="unused",
        )
        cls.outsider_person, cls.outsider_account = create_account("outsider", "student")

        AcademicManagementScope.objects.create(
            user_account=cls.faculty_manager_account, faculty=cls.faculty
        )
        AcademicManagementScope.objects.create(
            user_account=cls.department_manager_account, department=cls.department
        )

        other_faculty = Faculty.objects.create(
            faculty_name="دانشکده دیگر", faculty_code="OTH"
        )
        other_department = Department.objects.create(
            faculty=other_faculty, department_name="گروه دیگر", department_code="OTH"
        )
        cls.outside_lesson = Lesson.objects.create(
            lesson_code="SCH-OUT", title="درس خارج از محدوده", theory_units=2,
            practical_units=0, department=other_department,
        )
        outside_person = Person.objects.create_user(
            username="schedule-outside-teacher", password="Test@Password123",
            first_name="Outside", last_name="Teacher", email="schedule-outside@example.com",
            national_id="7700000099", birth_date=date(1980, 1, 1), birth_place="Test City",
        )
        cls.outside_teacher = Teacher.objects.create(
            person=outside_person, teacher_code="T-OUT", department=other_department,
            hire_date=date(2010, 1, 1),
        )
        cls.outside_classroom = Classroom.objects.create(
            building_name="ساختمان دیگر", room_number="OUT-1", capacity=40,
            classroom_type="lecture",
        )
        cls.outside_offering = CourseOffering.objects.create(
            lesson=cls.outside_lesson, term=cls.inactive_term,
            teacher=cls.outside_teacher, capacity=20, day_of_week=cls.saturday,
            start_time=time(12, 0), end_time=time(13, 0),
            classroom=cls.outside_classroom, is_active=True,
        )

    def login_as(self, person, account):
        self.client.force_login(person)
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()

    def post_json(self, path, payload):
        import json
        return self.client.post(path, data=json.dumps(payload), content_type="application/json")

    def offering_payload(self, **overrides):
        payload = {
            "lesson_id": self.active_offering.lesson_id,
            "term_id": self.active_term.pk,
            "teacher_id": self.active_offering.teacher_id,
            "capacity": 18,
            "start_time": "14:00",
            "end_time": "15:00",
            "classroom_id": self.active_offering.classroom_id,
            "day_of_week_id": self.saturday.pk,
        }
        payload.update(overrides)
        return payload

    def test_management_list_is_scoped_to_professor_and_faculty_manager(self):
        path = "/api/scheduling/offerings/manage/"
        self.login_as(self.professor_person, self.professor_account)
        professor_response = self.client.get(path)
        self.assertEqual(professor_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in professor_response.json()["offerings"]},
            {self.active_offering.pk},
        )

        self.login_as(self.faculty_manager_person, self.faculty_manager_account)
        manager_response = self.client.get(path)
        self.assertEqual(manager_response.status_code, 200)
        self.assertNotIn(
            self.outside_lesson.pk,
            {item["lesson"]["id"] for item in manager_response.json()["offerings"]},
        )

    def test_department_manager_can_create_offering_only_inside_department_scope(self):
        self.login_as(self.department_manager_person, self.department_manager_account)
        allowed = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(),
        )
        self.assertEqual(allowed.status_code, 201)
        denied = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(
                lesson_id=self.outside_lesson.pk,
                teacher_id=self.outside_teacher.pk,
                classroom_id=self.outside_classroom.pk,
                start_time="16:00", end_time="17:00",
            ),
        )
        self.assertEqual(denied.status_code, 403)

    def test_professor_and_student_cannot_create_course_offerings(self):
        self.login_as(self.professor_person, self.professor_account)
        professor_denied = self.post_json(
            "/api/scheduling/offerings/create/", self.offering_payload(start_time="16:00", end_time="17:00")
        )
        self.assertEqual(professor_denied.status_code, 403)
        self.login_as(self.outsider_person, self.outsider_account)
        student_denied = self.client.get("/api/scheduling/offerings/manage/")
        self.assertEqual(student_denied.status_code, 403)

    def test_offering_detail_is_hidden_outside_management_scope(self):
        self.login_as(self.department_manager_person, self.department_manager_account)
        response = self.client.get(
            f"/api/scheduling/offerings/{self.outside_offering.pk}/"
        )
        self.assertEqual(response.status_code, 404)

    def test_admin_can_create_and_activate_a_term(self):
        self.login_as(self.admin_person, self.admin_account)
        from django.utils import timezone
        now = timezone.now()
        payload = {
            "term_code": "S-14061", "academic_year": "1406-1407",
            "start_date": "2027-09-01", "end_date": "2028-01-30",
            "registration_start": (now - timedelta(days=1)).isoformat(),
            "registration_end": (now + timedelta(days=1)).isoformat(),
            "add_drop_start": (now + timedelta(days=2)).isoformat(),
            "add_drop_end": (now + timedelta(days=3)).isoformat(),
            "emergency_drop_start": (now + timedelta(days=4)).isoformat(),
            "emergency_drop_end": (now + timedelta(days=5)).isoformat(),
            "semester_id": self.active_term.semester_id,
        }
        created = self.post_json("/api/scheduling/terms/create/", payload)
        self.assertEqual(created.status_code, 201)
        new_term_id = created.json()["term"]["id"]
        self.assertFalse(Term.objects.get(pk=new_term_id).is_active)
        activated = self.client.post(f"/api/scheduling/terms/{new_term_id}/activate/")
        self.assertEqual(activated.status_code, 200)
        self.active_term.refresh_from_db()
        self.assertFalse(self.active_term.is_active)
        self.assertTrue(Term.objects.get(pk=new_term_id).is_active)

    def test_admin_can_update_term_windows_and_invalid_windows_are_rejected(self):
        # FUIT01: admins configure registration and add/drop windows per term.
        self.login_as(self.admin_person, self.admin_account)
        now = timezone.now()
        url = f"/api/scheduling/terms/{self.active_term.pk}/update/"
        valid = {
            "registration_start": (now + timedelta(days=10)).isoformat(),
            "registration_end": (now + timedelta(days=11)).isoformat(),
            "add_drop_start": (now + timedelta(days=12)).isoformat(),
            "add_drop_end": (now + timedelta(days=13)).isoformat(),
            "emergency_drop_start": (now + timedelta(days=14)).isoformat(),
            "emergency_drop_end": (now + timedelta(days=15)).isoformat(),
        }
        response = self.client.patch(
            url, data=json.dumps(valid), content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.active_term.refresh_from_db()
        self.assertEqual(
            self.active_term.registration_start,
            timezone.datetime.fromisoformat(valid["registration_start"]),
        )
        self.assertEqual(
            self.active_term.add_drop_end,
            timezone.datetime.fromisoformat(valid["add_drop_end"]),
        )

        invalid = {
            "registration_start": (now + timedelta(days=20)).isoformat(),
            "registration_end": (now + timedelta(days=19)).isoformat(),
        }
        rejected = self.client.patch(
            url, data=json.dumps(invalid), content_type="application/json"
        )
        self.assertEqual(rejected.status_code, 400)
        self.active_term.refresh_from_db()
        self.assertEqual(
            self.active_term.registration_start,
            timezone.datetime.fromisoformat(valid["registration_start"]),
        )

    def test_non_admin_cannot_manage_terms(self):
        self.login_as(self.faculty_manager_person, self.faculty_manager_account)
        self.assertEqual(self.client.get("/api/scheduling/terms/").status_code, 403)

    def test_invalid_offering_capacity_and_exam_date_pair_are_rejected(self):
        self.login_as(self.admin_person, self.admin_account)
        invalid_capacity = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(capacity=999),
        )
        invalid_exam = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(exam_date="2027-01-01"),
        )
        self.assertEqual(invalid_capacity.status_code, 400)
        self.assertEqual(invalid_exam.status_code, 400)

    def test_schedule_conflicts_reject_overlapping_teacher_and_classroom_assignments(self):
        self.login_as(self.admin_person, self.admin_account)
        teacher_conflict = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(
                classroom_id=self.inactive_offering.classroom_id,
                start_time="08:30", end_time="09:30",
            ),
        )
        self.assertEqual(teacher_conflict.status_code, 409)
        self.assertEqual(teacher_conflict.json()["error"]["code"], "teacher_schedule_conflict")

        classroom_conflict = self.post_json(
            "/api/scheduling/offerings/create/",
            self.offering_payload(
                teacher_id=self.inactive_offering.teacher_id,
                start_time="08:30", end_time="09:30",
            ),
        )
        self.assertEqual(classroom_conflict.status_code, 409)
        self.assertEqual(classroom_conflict.json()["error"]["code"], "classroom_schedule_conflict")

    def test_classroom_capacity_cannot_be_reduced_below_offering_capacity(self):
        self.login_as(self.admin_person, self.admin_account)
        response = self.client.patch(
            f"/api/classroom/{self.active_offering.classroom_id}/update/",
            data='{"capacity":10}', content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "classroom_capacity_in_use")

    def test_admin_can_update_and_deactivate_offering(self):
        self.login_as(self.admin_person, self.admin_account)
        updated = self.client.patch(
            f"/api/scheduling/offerings/{self.active_offering.pk}/update/",
            data='{"capacity":15}', content_type="application/json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["offering"]["capacity"], 15)
        deactivated = self.client.post(
            f"/api/scheduling/offerings/{self.active_offering.pk}/deactivate/"
        )
        self.assertEqual(deactivated.status_code, 200)
        self.active_offering.refresh_from_db()
        self.assertFalse(self.active_offering.is_active)

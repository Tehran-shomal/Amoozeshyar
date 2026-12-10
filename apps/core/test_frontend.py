"""آزمون جریان واقعی صفحه‌ها روی دیتابیس تست مستقل از دیتابیس محلی."""
from datetime import date, timedelta
from decimal import Decimal
from contextlib import redirect_stdout
from io import StringIO
import json
from django.test import TestCase
from django.test import SimpleTestCase
from django.test import tag
from django.utils import timezone
from apps.core import models as m
import re


class FrontendTeamStructureTests(SimpleTestCase):
    def test_team_manifests_cover_each_portal_page_once(self):
        from apps.core.frontend.registry import GROUPS, PAGES

        self.assertEqual(len(GROUPS), 6)
        declared = []
        for owner, (_, module) in GROUPS.items():
            self.assertTrue(hasattr(module, "PAGES"), f"{owner} must declare its pages")
            declared.extend(module.PAGES)

        self.assertEqual(len(declared), len(set(declared)), "a page has more than one owner")
        self.assertEqual(set(declared), set(PAGES))

    def test_frontend_lead_and_special_pages_are_explicit(self):
        from apps.core.frontend.registry import GROUPS
        from apps.core.frontend.mobina import SPECIAL_PAGES
        from apps.core.frontend.neyousha_pouya import COMPONENTS
        from apps.core.frontend.academic_services import MEMBER_PAGES

        self.assertEqual(GROUPS["neyousha_pouya"][0], "پویا و نیوشا (لید فرانت)")
        self.assertEqual(set(SPECIAL_PAGES), {"login", "dashboard"})
        self.assertIn("term_picker", COMPONENTS)
        self.assertEqual(set(MEMBER_PAGES), {"shahsavand", "omid"})
        self.assertEqual(len(MEMBER_PAGES["shahsavand"]), 6)
        self.assertEqual(len(MEMBER_PAGES["omid"]), 10)


class LiveFrontendTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        faculty = m.Faculty.objects.create(faculty_name="دانشکده", faculty_code="F")
        cls.faculty = faculty
        dep = m.Department.objects.create(faculty=faculty, department_name="گروه", department_code="D")
        field = m.Field.objects.create(department=dep, field_name="رشته آزمایشی", field_code="C")
        cls.users, cls.students = [], []
        for i in range(2):
            person = m.Person.objects.create_user(username=f"student{i}", password="test-pass",
                first_name=f"دانشجو{i}", last_name="آزمون", email=f"{i}@example.com",
                national_id=f"{i:010}", birth_date=date(2000, 1, i+1), birth_place="تهران")
            cls.users.append(person)
            cls.students.append(m.Student.objects.create(person=person, field=field,
                student_code=f"S{i}", application_date=date(2024, 1, 1)))
        now = timezone.now()
        cls.term = m.Term.objects.create(term_code="T1", academic_year="1405-1406",
            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
            registration_start=now-timedelta(days=1), registration_end=now+timedelta(days=1),
            add_drop_start=now-timedelta(days=1), add_drop_end=now+timedelta(days=1),
            emergency_drop_start=now-timedelta(days=1), emergency_drop_end=now+timedelta(days=1), is_active=True)
        m.Constant.objects.get_or_create(category="review_status", code="pending", defaults={"label":"در انتظار"})
        cls.kind = m.Constant.objects.create(category="service_request_type", code="certificate", label="گواهی")

    def test_anonymous_pages_require_login(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/portal/payments/").status_code, 302)
        self.assertEqual(self.client.get("/login/").status_code, 200)

    def test_home_dashboard_is_role_aware_and_uses_only_visible_navigation(self):
        student_shell = self.client
        student_shell.force_login(self.users[0])
        student_page = student_shell.get("/api/portal/pages/home/")
        self.assertEqual(student_page.status_code, 200)
        self.assertIn("dashboard-primary-grid", student_page.json()["html"])
        self.assertNotIn("role-dashboard-content", student_page.json()["html"])

        professor_role = m.Role.objects.create(role_name="professor")
        professor_account = m.UserAccount.objects.create(
            person=self.users[1], role=professor_role, username="home-professor-account", password="unused"
        )
        student_shell.force_login(self.users[1])
        session = student_shell.session
        session["user_account_id"] = professor_account.pk
        session.save()
        professor_page = student_shell.get("/api/portal/pages/home/")
        self.assertEqual(professor_page.status_code, 200)
        professor_html = professor_page.json()["html"]
        self.assertIn("role-dashboard-content", professor_html)
        self.assertIn('data-portal-role="professor"', professor_html)
        self.assertIn("مدیریت حضور و غیاب کلاس‌ها", professor_html)
        self.assertIn("ثبت و مدیریت نمرات کلاس‌ها", professor_html)
        self.assertNotIn("وضعیت مالی", professor_html)
        self.assertNotIn("شماره دانشجویی", professor_html)
        self.assertNotIn("انتخاب واحد", professor_html)
        self.assertNotIn("پرداخت شهریه", professor_html)

        staff_role = m.Role.objects.create(role_name="education_officer")
        staff_account = m.UserAccount.objects.create(
            person=self.users[1], role=staff_role, username="home-education-account", password="unused"
        )
        session = student_shell.session
        session["user_account_id"] = staff_account.pk
        session.save()
        staff_page = student_shell.get("/api/portal/pages/home/")
        self.assertEqual(staff_page.status_code, 200)
        staff_html = staff_page.json()["html"]
        self.assertIn("مرکز مدیریت و عملیات سامانه", staff_html)
        self.assertIn('data-portal-role="education_officer"', staff_html)
        self.assertIn("مرکز مدیریت", staff_html)
        self.assertNotIn("ثبت و مدیریت نمرات کلاس‌ها", staff_html)

    def test_finance_officer_sees_refund_and_fee_schedule_workspace(self):
        role = m.Role.objects.create(role_name="finance_officer")
        account = m.UserAccount.objects.create(person=self.users[0], role=role, username="finance-workspace", password="unused")
        self.client.force_login(self.users[0])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()
        response = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertEqual(html.count("data-management-resource"), 8)
        self.assertIn('data-resource-key="refunds"', html)
        self.assertIn('data-can-review="true"', html)
        fee_card = html.split('data-resource-key="fee-schedules"', 1)[1].split("</article>", 1)[0]
        self.assertIn("data-resource-create", fee_card)
        self.assertIn('data-can-toggle="true"', fee_card)
        self.assertIn('data-resource-key="fee-schedules"', html)
        self.assertIn('data-resource-key="payment-transactions"', html)
        queue = self.client.get("/api/tuition/refunds/review-queue/")
        self.assertEqual(queue.status_code, 200)

    def test_management_center_is_staff_only_and_uses_real_api_catalogue(self):
        self.client.force_login(self.users[0])
        self.assertEqual(self.client.get("/portal/management-center/").status_code, 403)

        manager = m.Person.objects.create_user(
            username="frontend_manager", password="test-pass",
            first_name="مدیر", last_name="آزمایش", email="manager@example.com",
            national_id="9999999999", birth_date=date(1980, 1, 1), birth_place="تهران",
            is_staff=True,
        )
        self.client.force_login(manager)
        self.assertEqual(self.client.get("/portal/management-center/").status_code, 403)
        admin_role = m.Role.objects.create(role_name="administrator")
        admin_account = m.UserAccount.objects.create(
            person=manager, role=admin_role, username="frontend-admin-account", password="unused"
        )
        session = self.client.session
        session["user_account_id"] = admin_account.pk
        session.save()
        shell = self.client.get("/portal/management-center/")
        self.assertEqual(shell.status_code, 200)
        self.assertContains(shell, "management-center")
        payload = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(payload.status_code, 200)
        html = payload.json()["html"]
        self.assertEqual(html.count("data-management-resource"), 38)
        self.assertIn("data-management-dialog", html)
        self.assertIn("data-management-editor", html)
        for key in ("accounts", "scopes", "constants", "roles", "system-settings", "lesson-groups", "online-classes", "parking-passes", "terms", "offerings"):
            self.assertIn(f'data-resource-key="{key}"', html)
        for key in ("accounts", "scopes", "constants", "roles", "system-settings", "lesson-groups", "online-classes", "parking-passes", "terms"):
            card = html.split(f'data-resource-key="{key}"', 1)[1].split("</article>", 1)[0]
            self.assertIn("data-resource-create", card)
            self.assertIn('data-can-update="true"', card)
        term_card = html.split('data-resource-key="terms"', 1)[1].split("</article>", 1)[0]
        self.assertIn("data-resource-create", term_card)
        self.assertIn('data-can-toggle="true"', term_card)
        fee_card = html.split('data-resource-key="fee-schedules"', 1)[1].split("</article>", 1)[0]
        self.assertIn("data-resource-create", fee_card)
        self.assertIn('data-can-toggle="true"', fee_card)
        self.assertNotIn('data-can-update="true"', fee_card)
        scope_card = html.split('data-resource-key="scopes"', 1)[1].split("</article>", 1)[0]
        self.assertIn('data-can-delete="true"', scope_card)

    def test_academic_managers_get_only_scoped_management_resources(self):
        role = m.Role.objects.create(role_name="faculty manager")
        account = m.UserAccount.objects.create(person=self.users[0], role=role, username="faculty-manager-account", password="unused")
        self.users[0].is_staff = True
        self.users[0].save(update_fields=["is_staff"])
        self.client.force_login(self.users[0])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()
        self.assertEqual(self.client.get("/portal/management-center/").status_code, 403)
        m.AcademicManagementScope.objects.create(user_account=account, faculty=self.faculty)
        shell = self.client.get("/portal/management-center/")
        self.assertEqual(shell.status_code, 200)
        self.assertContains(shell, "مرکز مدیریت و عملیات سامانه")
        self.assertNotContains(shell, "درخواست‌ها و مجوزها")
        payload = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(payload.status_code, 200)
        html = payload.json()["html"]
        manager_keys = {
            "faculties", "departments", "fields", "lessons", "prerequisites",
            "offerings", "transfers", "credit-transfers", "thesis-proposals",
            "graduation-audits", "change-logs",
        }
        self.assertEqual(html.count("data-management-resource"), len(manager_keys))
        self.assertEqual(html.count("data-resource-create"), 5)
        offering_card = html.split('data-resource-key="offerings"', 1)[1].split("</article>", 1)[0]
        self.assertIn('data-can-update="true"', offering_card)
        self.assertIn('data-can-toggle="true"', offering_card)
        self.assertIn("data-resource-create", offering_card)
        for key in manager_keys:
            self.assertIn(f'data-resource-key="{key}"', html)
        for key in ("accounts", "scopes", "constants", "roles", "student-services", "tickets", "system-settings"):
            self.assertNotIn(f'data-resource-key="{key}"', html)

    def test_education_officer_gets_only_authorized_review_queues(self):
        role = m.Role.objects.create(role_name="education_officer")
        account = m.UserAccount.objects.create(
            person=self.users[0], role=role, username="education-officer-account", password="unused"
        )
        self.client.force_login(self.users[0])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()

        shell = self.client.get("/portal/management-center/")
        self.assertEqual(shell.status_code, 200)
        payload = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(payload.status_code, 200)
        html = payload.json()["html"]
        allowed = {
            "student-services", "transfers", "credit-transfers", "grade-appeals",
            "thesis-proposals", "graduation-audits", "change-logs",
        }
        self.assertEqual(html.count("data-management-resource"), len(allowed))
        self.assertEqual(html.count("data-can-review=\"true\""), 6)
        self.assertNotIn("data-resource-create", html)
        for key in allowed:
            self.assertIn(f'data-resource-key="{key}"', html)
        for key in ("accounts", "scopes", "constants", "roles", "terms", "offerings", "tickets", "system-settings", "thesis-progress", "reports"):
            self.assertNotIn(f'data-resource-key="{key}"', html)
        self.assertEqual(self.client.get("/api/accounts/role-accounts/").status_code, 403)

    def test_non_management_roles_and_unscoped_staff_are_denied_management_center(self):
        staff = m.Person.objects.create_user(
            username="plain_staff", password="test-pass", first_name="کارمند", last_name="آزمایش",
            email="staff@example.com", national_id="8888888888", birth_date=date(1980, 1, 1),
            birth_place="تهران", is_staff=True,
        )
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/portal/management-center/").status_code, 403)

        for index, role_name in enumerate(("finance_officer", "professor")):
            person = m.Person.objects.create_user(
                username=f"restricted_role_{index}", password="test-pass", first_name=f"نقش{index}",
                last_name="آزمایش", email=f"restricted{index}@example.com",
                national_id=f"77777777{index:02d}", birth_date=date(1980, 1, 1), birth_place="تهران",
            )
            role = m.Role.objects.create(role_name=role_name)
            account = m.UserAccount.objects.create(
                person=person, role=role, username=f"restricted-account-{index}", password="unused"
            )
            self.client.force_login(person)
            session = self.client.session
            session["user_account_id"] = account.pk
            session.save()
            expected = 200 if role_name == "finance_officer" else 403
            self.assertEqual(self.client.get("/portal/management-center/").status_code, expected, role_name)

    def test_student_affairs_officer_gets_only_the_internship_review_queue(self):
        role = m.Role.objects.create(role_name="student_affairs_officer")
        account = m.UserAccount.objects.create(
            person=self.users[0], role=role, username="student-affairs-account", password="unused"
        )
        self.client.force_login(self.users[0])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()
        shell = self.client.get("/portal/management-center/")
        self.assertEqual(shell.status_code, 200)
        self.assertContains(shell, "پنل مدیریتی سامانه")
        self.assertContains(shell, "همکار گرامی، خوش آمدید")
        payload = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(payload.status_code, 200)
        html = payload.json()["html"]
        self.assertEqual(html.count("data-management-resource"), 1)
        self.assertIn('data-resource-key="internships"', html)
        self.assertIn('data-can-review="true"', html)
        self.assertNotIn("data-resource-create", html)
        self.assertNotIn('data-resource-key="accounts"', html)

    def test_scholarship_officer_gets_only_the_scholarship_review_queue(self):
        role = m.Role.objects.create(role_name="scholarship_officer")
        account = m.UserAccount.objects.create(
            person=self.users[0], role=role, username="scholarship-officer-account", password="unused"
        )
        self.client.force_login(self.users[0])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()
        shell = self.client.get("/portal/management-center/")
        self.assertEqual(shell.status_code, 200)
        self.assertContains(shell, "پنل مدیریتی سامانه")
        payload = self.client.get("/api/portal/pages/management-center/")
        self.assertEqual(payload.status_code, 200)
        html = payload.json()["html"]
        self.assertEqual(html.count("data-management-resource"), 1)
        self.assertIn('data-resource-key="scholarships"', html)
        self.assertIn('data-can-review="true"', html)
        self.assertNotIn("data-resource-create", html)
        self.assertNotIn('data-resource-key="accounts"', html)

    def test_professor_attendance_page_is_visible_only_to_professor_role(self):
        self.client.force_login(self.users[0])
        self.assertEqual(self.client.get("/portal/professor-attendance/").status_code, 403)
        self.assertEqual(self.client.get("/api/portal/pages/professor-attendance/").status_code, 403)
        self.assertEqual(self.client.get("/portal/professor-grades/").status_code, 403)
        self.assertEqual(self.client.get("/portal/professor-exams/").status_code, 403)
        self.assertEqual(self.client.get("/portal/professor-online-classes/").status_code, 403)
        self.assertEqual(self.client.get("/portal/professor-communications/").status_code, 403)

        role = m.Role.objects.create(role_name="professor")
        account = m.UserAccount.objects.create(
            person=self.users[1], role=role, username="professor-page-account", password="unused"
        )
        self.client.force_login(self.users[1])
        session = self.client.session
        session["user_account_id"] = account.pk
        session.save()
        response = self.client.get("/portal/professor-attendance/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-professor-attendance")
        self.assertContains(response, "professor_attendance.js")
        self.assertContains(response, "خدمات استاد")
        self.assertContains(response, "استاد گرامی، خوش آمدید")
        self.assertContains(response, "مدیریت حضور و غیاب کلاس‌ها")
        api_response = self.client.get("/api/portal/pages/professor-attendance/")
        self.assertEqual(api_response.status_code, 200)
        self.assertIn("data-professor-attendance", api_response.json()["html"])
        self.assertNotContains(response, "دانشجوی گرامی، خوش آمدید")
        grades_page = self.client.get("/portal/professor-grades/")
        self.assertEqual(grades_page.status_code, 200)
        self.assertContains(grades_page, "data-professor-grades")
        self.assertContains(grades_page, "professor_grades.js")
        grades_api = self.client.get("/api/portal/pages/professor-grades/")
        self.assertEqual(grades_api.status_code, 200)
        self.assertIn("data-professor-grades", grades_api.json()["html"])
        self.assertIn("data-professor-appeals", grades_api.json()["html"])
        self.assertIn("data-professor-surveys", grades_api.json()["html"])
        exams_page = self.client.get("/portal/professor-exams/")
        self.assertEqual(exams_page.status_code, 200)
        self.assertContains(exams_page, "data-professor-exams")
        self.assertContains(exams_page, "professor_exams.js")
        exams_api = self.client.get("/api/portal/pages/professor-exams/")
        self.assertEqual(exams_api.status_code, 200)
        self.assertIn("data-professor-exams", exams_api.json()["html"])
        self.assertIn("datetime-local", exams_api.json()["html"])
        self.assertIn("data-professor-question-panel", exams_api.json()["html"])
        online_page = self.client.get("/portal/professor-online-classes/")
        self.assertEqual(online_page.status_code, 200)
        self.assertContains(online_page, "data-professor-online-classes")
        self.assertContains(online_page, "professor_online_classes.js")
        online_api = self.client.get("/api/portal/pages/professor-online-classes/")
        self.assertEqual(online_api.status_code, 200)
        self.assertIn("data-professor-online-classes", online_api.json()["html"])
        communications_page = self.client.get("/portal/professor-communications/")
        self.assertEqual(communications_page.status_code, 200)
        self.assertContains(communications_page, "data-professor-communications")
        self.assertContains(communications_page, "professor_communications.js")
        communications_api = self.client.get("/api/portal/pages/professor-communications/")
        self.assertEqual(communications_api.status_code, 200)
        self.assertIn("data-professor-communications", communications_api.json()["html"])

    def test_all_pages_render_without_demo_person(self):
        from apps.core.frontend.registry import PAGES, GROUPS
        self.assertEqual(len(GROUPS), 6)
        self.client.force_login(self.users[0])
        for slug, definition in PAGES.items():
            if definition.get("staff") or definition.get("roles"):
                continue
            response = self.client.get(f"/portal/{slug}/")
            self.assertEqual(response.status_code, 200, slug)
            self.assertContains(response, 'data-portal-loading="true"', msg_prefix=slug)
            self.assertContains(
                response,
                f'data-page-api-url="/api/portal/pages/{slug}/"',
                msg_prefix=slug,
            )
            self.assertNotContains(response, self.users[0].full_name, msg_prefix=slug)
            self.assertNotContains(response, "ali.mohammadi@example.edu")
            api_response = self.client.get(f"/api/portal/pages/{slug}/")
            self.assertEqual(api_response.status_code, 200, slug)
            self.assertNotIn("ali.mohammadi@example.edu", api_response.json()["html"])
        home_shell = self.client.get("/")
        self.assertContains(
            home_shell,
            'data-page-api-url="/api/portal/pages/home/"',
        )
        self.assertNotContains(home_shell, "دانشجو0")
        self.assertIn("دانشجو0", self.client.get("/api/portal/pages/home/").json()["html"])

    def test_student_and_exam_cards_use_page_specific_real_data_templates(self):
        self.client.force_login(self.users[0])

        student_card = self.client.get("/api/portal/pages/student-card/").json()["html"]
        self.assertIn('class="digital-card"', student_card)
        self.assertIn(self.users[0].full_name, student_card)
        self.assertIn("S0", student_card)
        self.assertNotIn("23456789", student_card)

        exam_card = self.client.get("/api/portal/pages/exam-card/").json()["html"]
        self.assertIn("exam-card-student", exam_card)
        self.assertIn("exam-card-table", exam_card)
        self.assertIn("صدور کارت رسمی در دسترس نیست", exam_card)
        self.assertNotIn("data-demo-action", exam_card)
        self.assertNotIn("سالن ۱", exam_card)

    def test_published_virtual_exam_is_actionable_from_the_student_exam_card(self):
        day, _ = m.Constant.objects.get_or_create(
            category="day_of_week", code="saturday", defaults={"label": "شنبه"}
        )
        enrollment_status, _ = m.Constant.objects.get_or_create(
            category="enrollment_status", code="registered", defaults={"label": "ثبت‌شده"}
        )
        teacher_person = m.Person.objects.create_user(
            username="virtual-exam-teacher", password="test-pass",
            first_name="استاد", last_name="آزمون", email="virtual-exam-teacher@example.com",
            national_id="0098765432", birth_date=date(1980, 1, 1), birth_place="تهران",
        )
        teacher = m.Teacher.objects.create(
            person=teacher_person, teacher_code="T-VIRTUAL", department=self.faculty.departments.first(),
            hire_date=date(2010, 1, 1),
        )
        classroom = m.Classroom.objects.create(
            building_name="ساختمان آزمون", room_number="V-01", capacity=20, classroom_type="کلاس",
        )
        lesson = m.Lesson.objects.create(
            lesson_code="VIRTUAL-01", title="آزمون مجازی", theory_units=2,
            department=self.faculty.departments.first(),
        )
        offering = m.CourseOffering.objects.create(
            lesson=lesson, term=self.term, teacher=teacher, capacity=20,
            day_of_week=day, start_time=__import__("datetime").time(8, 0),
            end_time=__import__("datetime").time(10, 0), classroom=classroom,
            exam_date=date.today(), exam_time=__import__("datetime").time(10, 0),
        )
        enrollment = m.Enrollment.objects.create(
            student=self.students[0], offering=offering, status=enrollment_status,
        )
        exam = m.Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() + timedelta(minutes=5), duration_minutes=30,
        )
        question = m.ExamQuestion.objects.create(
            exam=exam, prompt="سؤال نمونه", question_type="essay",
            points=Decimal("5.00"), order=1,
        )
        now = timezone.now()
        exam.is_published = True
        exam.published_at = now
        exam.published_by = teacher_person
        exam.save()

        self.client.force_login(self.users[0])
        html = self.client.get("/api/portal/pages/exam-card/").json()["html"]
        self.assertIn(f'data-virtual-exam-start="{exam.pk}"', html)
        self.assertIn(lesson.title, html)

    def test_student_service_request_pages_expose_api_backed_form_and_type_codes(self):
        role = m.Role.objects.create(role_name="نقش فرم خدمات فرانت")
        user = self.users[0]
        m.UserAccount.objects.create(person=user, role=role, username="frontend-service-account", password="unused")
        kind, _ = m.Constant.objects.get_or_create(
            category="service_request_type", code="certificate",
            defaults={"label": "گواهی اشتغال", "is_active": True},
        )
        if not kind.is_active:
            kind.is_active = True
            kind.save(update_fields=["is_active"])
        self.client.force_login(user)

        response = self.client.get("/api/portal/pages/requests/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn("data-student-service-api", html)
        self.assertIn('data-code="certificate"', html)
        self.assertIn("service_request_data", html)

    def test_student_service_requests_render_owned_detail_actions_and_panel(self):
        user = self.users[0]
        student = m.Student.objects.get(person=user)
        kind = m.Constant.objects.get(category="service_request_type", code="certificate")
        status = m.Constant.objects.filter(category="service_decision_state").first()
        item = m.StudentServiceRequest.objects.create(
            service_requester=student, service_request_kind=kind,
            service_request_data="گواهی اشتغال به تحصیل", service_decision_state=status,
        )
        self.client.force_login(user)
        response = self.client.get("/api/portal/pages/requests/")
        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn(f'data-student-service-detail="{item.pk}"', html)
        self.assertIn("data-student-service-detail-panel", html)
        self.assertIn("گواهی اشتغال به تحصیل", html)

    def test_support_page_exposes_api_ticket_form_and_conversation_actions(self):
        category = m.TicketCategory.objects.create(name="پشتیبانی آموزشی")
        ticket = m.Ticket.objects.create(
            creator=self.users[0], category=category, subject="پیگیری ثبت‌نام", content="شرح مشکل",
        )
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/support/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn("data-support-api-form", html)
        self.assertIn(f'data-ticket-detail="{ticket.pk}"', html)
        self.assertIn("data-ticket-detail-panel", html)
        self.assertIn("data-ticket-reply-form", html)

    def test_messages_page_renders_api_composer_and_inbox_outbox_panels(self):
        role = m.Role.objects.create(role_name="نقش مکاتبه فرانت")
        account = m.UserAccount.objects.create(
            person=self.users[0], role=role, username="frontend-message-account", password="unused",
        )
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/messages/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn("data-communications-api-form", html)
        self.assertIn(f'data-sender-account-id="{account.pk}"', html)
        self.assertIn("data-communications-center", html)
        self.assertIn('data-communication-folder="inbox"', html)
        self.assertIn('data-communication-folder="outbox"', html)
        self.assertIn("data-communication-detail-panel", html)
        self.assertIn("data-communication-read", html)
        self.assertIn("data-communication-unread", html)

    def test_guest_request_page_exposes_api_submit_and_owned_detail_action(self):
        student = m.Student.objects.filter(person=self.users[0]).first()
        self.assertIsNotNone(student)
        transfer = m.TransferRequest.objects.create(
            student=student, destination_university="دانشگاه مقصد",
        )
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/guest-request/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn("data-transfer-request-api", html)
        self.assertIn(f'data-transfer-detail="{transfer.pk}"', html)
        self.assertIn("data-transfer-request-detail-panel", html)

    def test_credit_transfer_page_uses_student_scoped_api_and_renders_owned_requests(self):
        student = self.students[0]
        request = m.CreditTransferRequest.objects.create(
            student=student, source_university="دانشگاه مبدأ",
            status=m.Constant.objects.get(category="review_status", code="pending"),
        )
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/credit-transfer/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn("data-credit-transfer-api", html)
        self.assertIn(f'data-credit-transfer-detail="{request.pk}"', html)
        self.assertIn("data-credit-transfer-detail-panel", html)
        self.assertIn("دانشگاه مبدأ", html)

    def test_announcements_page_uses_official_communication_inbox(self):
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/announcements/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn('data-communication-type-code="official"', html)
        self.assertIn("اطلاعیه‌های رسمی استادان", html)
        self.assertIn("data-communication-detail-panel", html)
        self.assertNotIn("data-notifications-center", html)

    def test_notification_page_marks_read_forms_for_direct_notification_api(self):
        role = m.Role.objects.create(role_name="نقش اعلان فرانت")
        account = m.UserAccount.objects.create(
            person=self.users[0], role=role, username="frontend-notice-account", password="unused",
        )
        notification = m.Notification.objects.create(
            user=account, title="اعلان آزمایشی", message="متن اعلان",
        )
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/notifications/")

        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn('data-notification-read', html)
        self.assertIn(f'value="{notification.pk}"', html)
        self.assertIn('data-notifications-center', html)
        self.assertIn('data-notifications-list', html)
        self.assertIn('data-notifications-unread-count', html)
        self.assertIn('data-notifications-read-all', html)

    def test_only_the_current_navigation_group_is_open(self):
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/student-card/")
        details = re.findall(rb'<details class="nav-group"([^>]*)>', response.json()["html"].encode())
        opened = [attrs for attrs in details if re.search(rb"\bopen\b", attrs)]
        self.assertEqual(len(opened), 1)

    def test_academic_activities_use_a_real_profile_summary_and_link_grid(self):
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/academic-activities/")
        html = response.json()["html"]
        self.assertIn(self.users[0].full_name, html)
        self.assertIn("activity-summary-strip", html)
        self.assertIn("activity-links-grid", html)
        self.assertIn("واحدهای فعال", html)

    def test_payments_do_not_leak_another_student(self):
        for i, student in enumerate(self.students):
            m.Payment.objects.create(student=student, term=self.term, amount=100+i,
                payment_date=timezone.now(), tracking_code=f"PRIVATE-{i}")
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/payments/")
        html = response.json()["html"]
        # Transaction history must not duplicate the financial-management summary.
        self.assertNotIn("finance-summary-strip", html)
        self.assertIn("finance-transactions-panel", html)
        self.assertIn("PRIVATE-0", html)
        self.assertNotIn("PRIVATE-1", html)
        self.assertEqual(self.client.get("/api/portal/pages/payments/?student_code=S1").status_code, 403)

    def test_request_submission_assigns_owner_and_pending_on_server(self):
        self.client.force_login(self.users[0])
        response = self.client.post("/portal/requests/", {
            "service_request_kind": self.kind.pk, "service_request_data": "درخواست واقعی",
            "service_requester": self.students[1].pk, "service_decision_state": 999})
        self.assertEqual(response.status_code, 302)
        row = m.StudentServiceRequest.objects.get()
        self.assertEqual(row.service_requester, self.students[0])
        self.assertEqual(row.service_decision_state.code, "pending")

    def test_no_student_profile_has_explicit_empty_state(self):
        self.client.force_login(self.users[0])
        m.Student.objects.filter(pk=self.students[0].pk).delete()
        response = self.client.get("/api/portal/pages/home/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("پروندهٔ دانشجویی", response.json()["html"])

    def test_section_breadcrumb_uses_persian_labels(self):
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/transcript/")

        self.assertEqual(response.status_code, 200)
        self.assertIn('aria-label="مسیر صفحه"', response.json()["html"])
        self.assertIn("داشبورد", response.json()["html"])
        self.assertNotIn("????", response.json()["html"])

    def test_payment_page_does_not_fake_a_gateway(self):
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/secure-payment/")
        self.assertIn("درگاه", response.json()["html"])
        self.assertIn("finance-debt-panel", response.json()["html"])
        self.assertEqual(m.Payment.objects.count(), 0)

    def test_portal_page_api_returns_database_backed_html_and_profile_metadata(self):
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/transcript/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["page"], "transcript")
        self.assertEqual(response.json()["profile"]["student_code"], "S0")
        self.assertIn(self.users[0].full_name, response.json()["html"])
        self.assertIn('class="portal-shell"', response.json()["html"])

    def test_portal_page_api_returns_json_authentication_error(self):
        response = self.client.get("/api/portal/pages/transcript/")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "authentication_required")

    def test_portal_page_api_keeps_student_profiles_scoped(self):
        self.client.force_login(self.users[0])

        response = self.client.get("/api/portal/pages/transcript/?student_code=S1")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "permission_denied")

    def test_portal_page_api_returns_bound_form_errors_as_json(self):
        self.client.force_login(self.users[0])

        response = self.client.post(
            "/api/portal/pages/financial-aid/?student_code=S0&term=T1",
            data=json.dumps({"scholarship_type": "", "scholarship_reason": "درخواست واقعی"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "validation_error")
        self.assertIn("درخواست واقعی", response.json()["html"])
        self.assertIn("errorlist", response.json()["html"])

    def test_portal_page_api_submits_valid_existing_form(self):
        self.client.force_login(self.users[0])

        response = self.client.post(
            "/api/portal/pages/financial-aid/?student_code=S0&term=T1",
            data=json.dumps({"scholarship_type": "وام", "scholarship_reason": "درخواست واقعی"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect"], "/portal/financial-aid/?student_code=S0&term=T1")
        self.assertTrue(m.ScholarshipApplication.objects.filter(
            scholarship_applicant=self.students[0], scholarship_type="وام"
        ).exists())


    def test_student_can_submit_owned_loan_request_from_financial_aid_page(self):
        self.client.force_login(self.users[0])
        response = self.client.post(
            "/api/portal/pages/financial-aid/?student_code=S0&term=T1",
            data=json.dumps({
                "application_kind": "loan",
                "amount": "1250000.50",
                "installment_count": 5,
                "reason": "درخواست تسهیلات شهریه",
                "term": self.term.pk,
                "student_id": self.students[1].pk,
                "status": "approved",
            }),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        loan = m.LoanRequest.objects.get()
        self.assertEqual(loan.student, self.students[0])
        self.assertEqual(loan.amount, Decimal("1250000.50"))
        self.assertEqual(loan.installment_count, 5)
        self.assertEqual(loan.term, self.term)
        self.assertEqual(loan.status, m.LoanRequest.Status.PENDING_STUDENT_AFFAIRS)
        self.assertEqual(loan.installments.count(), 0)

    def test_financial_aid_page_renders_both_loan_and_scholarship_forms(self):
        self.client.force_login(self.users[0])
        response = self.client.get("/api/portal/pages/financial-aid/?student_code=S0&term=T1")
        self.assertEqual(response.status_code, 200)
        html = response.json()["html"]
        self.assertIn('name="application_kind" value="loan"', html)
        self.assertIn('name="application_kind" value="scholarship"', html)
        self.assertIn("برنامه اقساط", html)


    def test_loan_request_form_rejects_reason_longer_than_api_limit(self):
        self.client.force_login(self.users[0])
        response = self.client.post(
            "/api/portal/pages/financial-aid/?student_code=S0&term=T1",
            data=json.dumps({
                "application_kind": "loan", "amount": "1000.00",
                "installment_count": 2, "reason": "x" * 3001,
            }),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(m.LoanRequest.objects.count(), 0)


@tag("seeded_frontend")
class SeededFrontendSmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Execute the user's root seed only inside Django's temporary test database.
        import seed_data
        with redirect_stdout(StringIO()):
            seed_data.run()

    def test_seeded_student_can_render_every_owned_page(self):
        from apps.core.frontend.registry import PAGES
        student_user = m.Person.objects.get(username="student1")
        student = m.Student.objects.get(person=student_user)
        self.client.force_login(student_user)
        response = self.client.get("/api/portal/pages/home/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(student_user.full_name, response.json()["html"])
        for slug, definition in PAGES.items():
            if definition.get("staff") or definition.get("roles"):
                continue
            response = self.client.get(f"/api/portal/pages/{slug}/")
            self.assertEqual(response.status_code, 200, slug)

        enrollment = m.Enrollment.objects.filter(
            student=student, offering__term__is_active=True
        ).select_related("offering__lesson").first()
        self.assertIsNotNone(enrollment)
        student_card = self.client.get("/api/portal/pages/student-card/").json()["html"]
        exam_card = self.client.get("/api/portal/pages/exam-card/").json()["html"]
        schedule = self.client.get("/api/portal/pages/schedule/").json()["html"]
        self.assertIn(student.student_code, student_card)
        self.assertIn(enrollment.offering.lesson.title, exam_card)
        self.assertIn(enrollment.offering.lesson.title, schedule)
        self.assertIn("برنامه هفتگی", schedule)

    def test_seeded_student_can_submit_owned_requests(self):
        student_user = m.Person.objects.get(username="student1")
        student = m.Student.objects.get(person=student_user)
        self.client.force_login(student_user)
        term = m.Term.objects.get(is_active=True)
        enrollment = m.Enrollment.objects.filter(student=student, offering__term=term).first()
        self.assertIsNotNone(enrollment)
        response = self.client.post("/portal/grade-appeal/", {
            "enrollment": enrollment.pk, "appeal_reason": "بررسی مجدد نمره"})
        self.assertEqual(response.status_code, 302)
        appeal = m.GradeAppeal.objects.get(enrollment=enrollment)
        self.assertEqual(appeal.appeal_status.code, "pending")

        response = self.client.post("/portal/guest-request/", {"destination_university": "دانشگاه مقصد"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(m.TransferRequest.objects.filter(student=student, destination_university="دانشگاه مقصد").exists())

        service_kind = m.Constant.objects.get(category="service_request_type", code="certificate")
        response = self.client.post("/portal/graduation/", {
            "service_request_kind": service_kind.pk, "service_request_data": "پرونده فارغ‌التحصیلی"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(m.StudentServiceRequest.objects.filter(
            service_requester=student, service_request_data__contains="فارغ‌التحصیلی").exists())

        response = self.client.post("/portal/financial-aid/", {
            "scholarship_type": "وام", "scholarship_reason": "درخواست تسهیلات"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(m.ScholarshipApplication.objects.get(scholarship_applicant=student).scholarship_status.code, "pending")

        internship_type = m.Constant.objects.filter(category="internship_request_type", is_active=True).first()
        response = self.client.post("/portal/internship/", {
            "request_type": internship_type.pk, "company_name": "سازمان مقصد",
            "intern_start_date": "2026-12-10", "duration_hours": 40})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(m.Internship.objects.filter(student=student, company_name="سازمان مقصد", duration_hours=40).exists())

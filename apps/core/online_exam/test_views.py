from datetime import date, timedelta, time
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.enrollment.test_services import EnrollmentFixtures
from apps.core.models import Constant, Exam, ExamQuestion, ExamChoice, ExamAttempt, ExamAnswer, Grade


class OnlineExamAPITests(EnrollmentFixtures):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.person)

    def test_anonymous_access_is_rejected(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("online_exam:list")).status_code, 401)
        self.assertEqual(self.client.get(reverse("online_exam:results")).status_code, 401)

    def test_exam_schedule_uses_course_offering_exam_date_and_time(self):
        exam_date = date.today() + timedelta(days=40)
        offering = self.create_offering(exam_date=exam_date, exam_time=time(9, 30))
        self.make_enrollment(self.student, offering)

        response = self.client.get(reverse("online_exam:list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["exams"]), 1)
        row = response.json()["exams"][0]
        self.assertEqual(row["offering_id"], offering.pk)
        self.assertEqual(row["date"], exam_date.isoformat())
        self.assertEqual(row["time"], "09:30:00")
        self.assertEqual(row["course"], offering.lesson.title)

    def test_explicit_exam_record_overrides_offering_date_and_exposes_type(self):
        offering = self.create_offering(
            exam_date=date.today() + timedelta(days=20), exam_time=time(10, 0)
        )
        self.make_enrollment(self.student, offering)
        exam_type = Constant.objects.create(category="exam_type", code="final", label="پایان‌ترم")
        explicit_date = date.today() + timedelta(days=25)
        exam = Exam.objects.create(offering=offering, exam_date=explicit_date, exam_type=exam_type)
        second_exam = Exam.objects.create(
            offering=offering,
            exam_date=explicit_date + timedelta(days=5),
            exam_type=Constant.objects.create(category="exam_type", code="midterm", label="میان‌ترم"),
        )

        response = self.client.get(reverse("online_exam:list"))
        rows = response.json()["exams"]

        self.assertEqual(len(rows), 2)
        row = next(item for item in rows if item["id"] == exam.pk)
        self.assertEqual(row["date"], explicit_date.isoformat())
        self.assertEqual(row["type"], {"code": "final", "label": "پایان‌ترم"})
        self.assertEqual(row["classroom"], f"{offering.classroom.building_name} - {offering.classroom.room_number}")
        self.assertIn(second_exam.pk, [item["id"] for item in rows])

    def test_exam_schedule_does_not_include_dropped_enrollments(self):
        offering = self.create_offering(
            exam_date=date.today() + timedelta(days=30), exam_time=time(11, 0)
        )
        self.make_enrollment(self.student, offering, status_code="dropped")

        response = self.client.get(reverse("online_exam:list"))

        self.assertEqual(response.json()["exams"], [])

    def test_results_are_limited_to_the_authenticated_student(self):
        offering = self.create_offering()
        enrollment = self.make_enrollment(self.student, offering)
        Grade.objects.create(enrollment=enrollment, score=Decimal("18.50"), status=Grade.Status.FINALIZED)

        response = self.client.get(reverse("online_exam:results"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertEqual(response.json()["results"][0]["score"], "18.50")

    def test_virtual_exam_teacher_publishes_and_student_submits_attempt(self):
        import json
        from django.utils import timezone

        exam_date = date.today()
        offering = self.create_offering(exam_date=exam_date, exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        teacher_person = offering.teacher.person
        self.client.force_login(teacher_person)
        starts_at = (timezone.now() - timedelta(minutes=1)).isoformat()
        created = self.client.post(
            reverse("online_exam:manage-create"),
            data=json.dumps({
                "offering_id": offering.pk,
                "exam_date": exam_date.isoformat(),
                "starts_at": starts_at,
                "duration_minutes": 30,
            }),
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        exam_id = created.json()["exam"]["id"]

        question_response = self.client.post(
            reverse("online_exam:manage-questions", args=[exam_id]),
            data=json.dumps({
                "prompt": "کدام گزینه درست است؟",
                "question_type": "single_choice",
                "points": "2.50",
                "order": 1,
                "choices": [
                    {"text": "گزینه الف", "is_correct": False},
                    {"text": "گزینه ب", "is_correct": True},
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(question_response.status_code, 201, question_response.content)
        question = question_response.json()["question"]
        correct_choice = next(item for item in question["choices"] if item["is_correct"])

        published = self.client.post(reverse("online_exam:manage-publish", args=[exam_id]))
        self.assertEqual(published.status_code, 200, published.content)
        self.assertTrue(published.json()["exam"]["is_published"])

        self.client.force_login(self.person)
        started = self.client.post(reverse("online_exam:attempt-start", args=[exam_id]))
        self.assertEqual(started.status_code, 201, started.content)
        attempt = started.json()["attempt"]
        self.assertEqual(attempt["status"], ExamAttempt.Status.IN_PROGRESS)
        repeated_start = self.client.post(reverse("online_exam:attempt-start", args=[exam_id]))
        self.assertEqual(repeated_start.status_code, 200)
        self.assertEqual(repeated_start.json()["attempt"]["id"], attempt["id"])
        self.assertNotIn("is_correct", str(attempt["questions"]))
        self.assertNotIn("is_correct", str(attempt["questions"][0]["choices"]))

        saved = self.client.post(
            reverse("online_exam:attempt-answer", args=[attempt["id"]]),
            data=json.dumps({"question_id": question["id"], "choice_id": correct_choice["id"]}),
            content_type="application/json",
        )
        self.assertEqual(saved.status_code, 200, saved.content)
        submitted = self.client.post(reverse("online_exam:attempt-submit", args=[attempt["id"]]))
        self.assertEqual(submitted.status_code, 200, submitted.content)
        self.assertEqual(submitted.json()["attempt"]["status"], ExamAttempt.Status.SUBMITTED)

        locked_answer = self.client.post(
            reverse("online_exam:attempt-answer", args=[attempt["id"]]),
            data=json.dumps({"question_id": question["id"], "choice_id": correct_choice["id"]}),
            content_type="application/json",
        )
        self.assertEqual(locked_answer.status_code, 409)
        self.assertEqual(ExamAnswer.objects.filter(attempt_id=attempt["id"]).count(), 1)
        repeated_submit = self.client.post(reverse("online_exam:attempt-submit", args=[attempt["id"]]))
        self.assertEqual(repeated_submit.status_code, 200)
        repeated_start_after_submit = self.client.post(reverse("online_exam:attempt-start", args=[exam_id]))
        self.assertEqual(repeated_start_after_submit.status_code, 409)

    def test_exam_attempt_details_are_private_to_the_owning_student(self):
        from django.utils import timezone
        from apps.core.online_exam.services import publish_exam

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() - timedelta(minutes=1), duration_minutes=30,
        )
        question = ExamQuestion.objects.create(
            exam=exam, prompt="سؤال تشریحی", question_type="essay",
            points=Decimal("3.00"), order=1,
        )
        publish_exam(exam, self.person)
        started = self.client.post(reverse("online_exam:attempt-start", args=[exam.pk]))
        attempt_id = started.json()["attempt"]["id"]
        other_student = self.create_student("S-OTHER-EXAM", "0077777777")
        self.client.force_login(other_student.person)
        response = self.client.get(reverse("online_exam:attempt-detail", args=[attempt_id]))
        self.assertEqual(response.status_code, 404)

    def test_objective_exam_answers_are_auto_graded_on_submission(self):
        import json
        from django.utils import timezone

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        teacher = offering.teacher.person
        exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() - timedelta(minutes=1), duration_minutes=30,
        )
        question = ExamQuestion.objects.create(
            exam=exam, prompt="سؤال تستی", question_type="single_choice",
            points=Decimal("2.50"), order=1,
        )
        wrong = ExamChoice.objects.create(question=question, text="غلط", order=1, is_correct=False)
        correct = ExamChoice.objects.create(question=question, text="صحیح", order=2, is_correct=True)
        from apps.core.online_exam.services import publish_exam
        publish_exam(exam, teacher)
        self.client.force_login(self.person)
        started = self.client.post(reverse("online_exam:attempt-start", args=[exam.pk]))
        attempt_id = started.json()["attempt"]["id"]
        saved = self.client.post(
            reverse("online_exam:attempt-answer", args=[attempt_id]),
            data=json.dumps({"question_id": question.pk, "choice_id": correct.pk}),
            content_type="application/json",
        )
        self.assertEqual(saved.status_code, 200)
        submitted = self.client.post(reverse("online_exam:attempt-submit", args=[attempt_id]))
        self.assertEqual(submitted.status_code, 200)
        attempt = ExamAttempt.objects.get(pk=attempt_id)
        self.assertEqual(attempt.grading_status, ExamAttempt.GradingStatus.GRADED)
        self.assertEqual(attempt.earned_points, Decimal("2.50"))
        self.assertEqual(attempt.max_points, Decimal("2.50"))
        self.assertIsNone(attempt.graded_by_id)
        detail = self.client.get(reverse("online_exam:attempt-detail", args=[attempt_id])).json()["attempt"]
        self.assertEqual(detail["earned_points"], "2.50")

    def test_text_exam_requires_teacher_grading_and_student_sees_score_afterward(self):
        import json
        from django.utils import timezone
        from apps.core.online_exam.services import publish_exam

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        teacher = offering.teacher.person
        exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() - timedelta(minutes=1), duration_minutes=30,
        )
        question = ExamQuestion.objects.create(
            exam=exam, prompt="پاسخ تشریحی", question_type="essay",
            points=Decimal("5.00"), order=1,
        )
        publish_exam(exam, teacher)
        self.client.force_login(self.person)
        attempt_id = self.client.post(
            reverse("online_exam:attempt-start", args=[exam.pk])
        ).json()["attempt"]["id"]
        self.client.post(
            reverse("online_exam:attempt-answer", args=[attempt_id]),
            data=json.dumps({"question_id": question.pk, "answer_text": "پاسخ دانشجو"}),
            content_type="application/json",
        )
        self.client.post(reverse("online_exam:attempt-submit", args=[attempt_id]))
        attempt = ExamAttempt.objects.get(pk=attempt_id)
        self.assertEqual(attempt.grading_status, ExamAttempt.GradingStatus.MANUAL_REVIEW)
        self.assertEqual(attempt.earned_points, Decimal("0"))
        hidden = self.client.get(reverse("online_exam:attempt-detail", args=[attempt_id])).json()["attempt"]
        self.assertIsNone(hidden["earned_points"])
        answer = ExamAnswer.objects.get(attempt=attempt, question=question)

        self.client.force_login(teacher)
        queue = self.client.get(reverse("online_exam:manage-attempts", args=[exam.pk]))
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.json()["attempts"][0]["answers"][0]["answer_text"], "پاسخ دانشجو")
        invalid = self.client.post(
            reverse("online_exam:attempt-grade", args=[attempt_id]),
            data=json.dumps({"grades": [{"answer_id": answer.pk, "points": "5.01"}]}),
            content_type="application/json",
        )
        self.assertEqual(invalid.status_code, 400)
        graded = self.client.post(
            reverse("online_exam:attempt-grade", args=[attempt_id]),
            data=json.dumps({"grades": [{"answer_id": answer.pk, "points": "4.25", "feedback": "پاسخ مناسب"}]}),
            content_type="application/json",
        )
        self.assertEqual(graded.status_code, 200, graded.content)
        self.assertEqual(graded.json()["attempt"]["earned_points"], "4.25")
        attempt.refresh_from_db()
        self.assertEqual(attempt.grading_status, ExamAttempt.GradingStatus.GRADED)
        self.assertEqual(attempt.graded_by_id, teacher.pk)
        self.client.force_login(self.person)
        visible = self.client.get(reverse("online_exam:attempt-detail", args=[attempt_id])).json()["attempt"]
        self.assertEqual(visible["earned_points"], "4.25")
        self.assertEqual(ExamAnswer.objects.get(pk=answer.pk).feedback, "پاسخ مناسب")
        self.assertFalse(Grade.objects.filter(enrollment__student=self.student, enrollment__offering=offering).exists())

        # Exam assessment results are exposed separately from finalized course grades.
        results = self.client.get(reverse("online_exam:results"))
        self.assertEqual(results.status_code, 200)
        self.assertEqual(results.json()["results"], [])
        self.assertEqual(results.json()["exam_results"][0]["earned_points"], "4.25")
        self.assertEqual(results.json()["exam_results"][0]["max_points"], "5.00")
        transcript = self.client.get("/api/portal/pages/transcript/")
        self.assertEqual(transcript.status_code, 200)
        self.assertIn("نتایج آزمون مجازی", transcript.json()["html"])
        self.assertIn("4.25", transcript.json()["html"])
        self.assertIn("در معدل کل و کارنامهٔ نهایی محاسبه نمی‌شوند", transcript.json()["html"])
        self.client.force_login(teacher)
        duplicate = self.client.post(
            reverse("online_exam:attempt-grade", args=[attempt_id]),
            data=json.dumps({"grades": [{"answer_id": answer.pk, "points": "4.25"}]}),
            content_type="application/json",
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_only_assigned_teacher_can_grade_exam_attempt(self):
        import json
        from django.utils import timezone
        from apps.core.online_exam.services import publish_exam

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() - timedelta(minutes=1), duration_minutes=30,
        )
        question = ExamQuestion.objects.create(
            exam=exam, prompt="تشریحی", question_type="essay",
            points=Decimal("3.00"), order=1,
        )
        publish_exam(exam, offering.teacher.person)
        self.client.force_login(self.person)
        attempt_id = self.client.post(reverse("online_exam:attempt-start", args=[exam.pk])).json()["attempt"]["id"]
        self.client.post(
            reverse("online_exam:attempt-answer", args=[attempt_id]),
            data=json.dumps({"question_id": question.pk, "answer_text": "جواب"}),
            content_type="application/json",
        )
        self.client.post(reverse("online_exam:attempt-submit", args=[attempt_id]))
        other_offering = self.create_offering()
        self.client.force_login(other_offering.teacher.person)
        response = self.client.post(
            reverse("online_exam:attempt-grade", args=[attempt_id]),
            data=json.dumps({"grades": []}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_expired_attempts_are_committed_and_auto_graded(self):
        from django.utils import timezone
        from apps.core.online_exam.services import (
            ExamWorkflowError, publish_exam, start_exam_attempt, save_exam_answer,
        )

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.make_enrollment(self.student, offering)
        teacher = offering.teacher.person
        start = timezone.now() - timedelta(minutes=2)

        # Expiration discovered while saving an answer must commit submission and grading.
        answer_exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=start, duration_minutes=1,
        )
        answer_question = ExamQuestion.objects.create(
            exam=answer_exam, prompt="سؤال تستی", question_type="single_choice",
            points=Decimal("2.00"), order=1,
        )
        choice = ExamChoice.objects.create(
            question=answer_question, text="گزینه صحیح", order=1, is_correct=True,
        )
        ExamChoice.objects.create(
            question=answer_question, text="گزینه غلط", order=2, is_correct=False,
        )
        publish_exam(answer_exam, teacher, now=start)
        attempt, _ = start_exam_attempt(self.student, answer_exam.pk, now=start)
        expired_answer, expired = save_exam_answer(
            attempt.pk, self.student, answer_question.pk, choice_id=choice.pk,
            now=attempt.deadline_at,
        )
        self.assertIsNone(expired_answer)
        self.assertTrue(expired)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(attempt.grading_status, ExamAttempt.GradingStatus.GRADED)
        self.assertEqual(attempt.earned_points, Decimal("0.00"))

        # Expiration discovered by a repeated start must also commit, not roll back.
        start_exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=start, duration_minutes=1,
        )
        ExamQuestion.objects.create(
            exam=start_exam, prompt="پاسخ تشریحی", question_type="essay",
            points=Decimal("3.00"), order=1,
        )
        publish_exam(start_exam, teacher, now=start)
        second_attempt, _ = start_exam_attempt(self.student, start_exam.pk, now=start)
        with self.assertRaises(ExamWorkflowError):
            start_exam_attempt(self.student, start_exam.pk, now=second_attempt.deadline_at)
        second_attempt.refresh_from_db()
        self.assertEqual(second_attempt.status, ExamAttempt.Status.SUBMITTED)
        self.assertEqual(second_attempt.grading_status, ExamAttempt.GradingStatus.GRADED)
        self.assertEqual(second_attempt.earned_points, Decimal("0.00"))

    def test_virtual_exam_requires_enrollment_and_published_exam(self):
        from django.utils import timezone

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        exam = Exam.objects.create(
            offering=offering, exam_date=date.today(),
            starts_at=timezone.now() - timedelta(minutes=1), duration_minutes=30,
        )
        unavailable = self.client.post(reverse("online_exam:attempt-start", args=[exam.pk]))
        self.assertEqual(unavailable.status_code, 404)
        self.assertEqual(unavailable.json()["error"]["code"], "exam_unavailable")

        exam.is_published = True
        exam.published_at = timezone.now()
        exam.published_by = self.person
        exam.save()
        not_enrolled = self.client.post(reverse("online_exam:attempt-start", args=[exam.pk]))
        self.assertEqual(not_enrolled.status_code, 403)
        self.assertEqual(not_enrolled.json()["error"]["code"], "exam_enrollment_required")

    def test_virtual_exam_cannot_be_published_without_questions(self):
        import json
        from django.utils import timezone

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        self.client.force_login(offering.teacher.person)
        response = self.client.post(
            reverse("online_exam:manage-create"),
            data=json.dumps({
                "offering_id": offering.pk, "exam_date": date.today().isoformat(),
                "starts_at": (timezone.now() - timedelta(minutes=1)).isoformat(),
                "duration_minutes": 20,
            }),
            content_type="application/json",
        )
        exam_id = response.json()["exam"]["id"]
        publish = self.client.post(reverse("online_exam:manage-publish", args=[exam_id]))
        self.assertEqual(publish.status_code, 400)
        self.assertEqual(publish.json()["error"]["code"], "exam_has_no_questions")

    def test_virtual_exam_questions_and_schedule_are_locked_after_publication(self):
        import json
        from django.utils import timezone

        offering = self.create_offering(exam_date=date.today(), exam_time=time(10, 0))
        teacher = offering.teacher.person
        self.client.force_login(teacher)
        created = self.client.post(
            reverse("online_exam:manage-create"),
            data=json.dumps({
                "offering_id": offering.pk, "exam_date": date.today().isoformat(),
                "starts_at": (timezone.now() - timedelta(minutes=1)).isoformat(),
                "duration_minutes": 20,
            }),
            content_type="application/json",
        )
        exam_id = created.json()["exam"]["id"]
        question = self.client.post(
            reverse("online_exam:manage-questions", args=[exam_id]),
            data=json.dumps({
                "prompt": "سؤال تشریحی", "question_type": "essay",
                "points": "5", "order": 1,
            }),
            content_type="application/json",
        )
        self.assertEqual(question.status_code, 201)
        self.client.post(reverse("online_exam:manage-publish", args=[exam_id]))
        update = self.client.patch(
            reverse("online_exam:manage-update", args=[exam_id]),
            data=json.dumps({"exam_date": (date.today() + timedelta(days=1)).isoformat()}),
            content_type="application/json",
        )
        self.assertEqual(update.status_code, 409)
        add_question = self.client.post(
            reverse("online_exam:manage-questions", args=[exam_id]),
            data=json.dumps({
                "prompt": "سؤال دوم", "question_type": "essay",
                "points": "5", "order": 2,
            }),
            content_type="application/json",
        )
        self.assertEqual(add_question.status_code, 409)

    def test_assigned_teacher_can_manage_explicit_exam(self):
        import json
        offering = self.create_offering()
        teacher_person = offering.teacher.person
        exam_type = Constant.objects.create(category="exam_type", code="oral", label="شفاهی")
        self.client.force_login(teacher_person)
        create = self.client.post(
            reverse("online_exam:manage-create"),
            data=json.dumps({"offering_id": offering.pk, "exam_date": (date.today() + timedelta(days=60)).isoformat(), "exam_type_id": exam_type.pk}),
            content_type="application/json",
        )
        self.assertEqual(create.status_code, 201, create.content)
        exam_id = create.json()["exam"]["id"]
        self.assertEqual(self.client.get(reverse("online_exam:manage-list")).status_code, 200)
        update = self.client.patch(
            reverse("online_exam:manage-update", args=[exam_id]),
            data=json.dumps({"exam_date": (date.today() + timedelta(days=61)).isoformat()}),
            content_type="application/json",
        )
        self.assertEqual(update.status_code, 200, update.content)
        delete = self.client.delete(reverse("online_exam:manage-delete", args=[exam_id]))
        self.assertEqual(delete.status_code, 200)
        self.assertFalse(Exam.objects.filter(pk=exam_id).exists())

    def test_student_cannot_manage_explicit_exams(self):
        import json
        offering = self.create_offering()
        response = self.client.post(
            reverse("online_exam:manage-create"),
            data=json.dumps({"offering_id": offering.pk, "exam_date": (date.today() + timedelta(days=60)).isoformat()}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

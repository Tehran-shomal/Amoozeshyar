"""Virtual-exam publication, participation and submission workflows."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.models import (
    Enrollment, Exam, ExamAnswer, ExamAttempt, ExamChoice, ExamQuestion,
)


class ExamWorkflowError(ValueError):
    def __init__(self, code, message, status=400):
        self.code = code
        self.message = message
        self.status = status
        super().__init__(message)


def publish_exam(exam, actor, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        locked = Exam.objects.select_for_update().get(pk=exam.pk)
        if locked.is_published:
            raise ExamWorkflowError("exam_already_published", "This exam has already been published.", 409)
        if not locked.starts_at or not locked.duration_minutes or locked.duration_minutes <= 0:
            raise ExamWorkflowError("exam_schedule_incomplete", "Set a valid start time and duration before publication.")
        questions = list(locked.questions.prefetch_related("choices").order_by("order", "pk"))
        if not questions:
            raise ExamWorkflowError("exam_has_no_questions", "At least one question is required before publication.")
        for question in questions:
            choices = list(question.choices.all())
            if question.question_type in (
                ExamQuestion.QuestionType.SINGLE_CHOICE,
                ExamQuestion.QuestionType.TRUE_FALSE,
            ):
                expected = 2 if question.question_type == ExamQuestion.QuestionType.TRUE_FALSE else 2
                if len(choices) < expected or sum(choice.is_correct for choice in choices) != 1:
                    raise ExamWorkflowError(
                        "invalid_question_choices",
                        f"Question {question.order} must have at least two choices and exactly one correct choice.",
                    )
            elif choices:
                raise ExamWorkflowError(
                    "unexpected_question_choices",
                    f"Question {question.order} must not contain choices for this question type.",
                )
        locked.is_published = True
        locked.published_at = now
        locked.published_by = actor
        locked.full_clean()
        locked.save()
        return locked


def start_exam_attempt(student, exam_id, now=None):
    now = now or timezone.now()
    expired_attempt = False
    with transaction.atomic():
        exam = Exam.objects.select_for_update().filter(pk=exam_id, is_published=True).first()
        if exam is None:
            raise ExamWorkflowError("exam_unavailable", "This exam is not available.", 404)
        deadline = exam.starts_at + timedelta(minutes=exam.duration_minutes)
        if now < exam.starts_at:
            raise ExamWorkflowError("exam_not_started", "The exam has not started yet.", 409)
        enrolled = Enrollment.objects.filter(
            student=student, offering_id=exam.offering_id
        ).filter(
            Q(status__isnull=True)
            | (
                ~Q(status__code__iexact="dropped")
                & ~Q(status__code__iexact="cancelled")
                & ~Q(status__code__iexact="canceled")
            )
        ).exists()
        if not enrolled:
            raise ExamWorkflowError("exam_enrollment_required", "You are not enrolled in this course.", 403)
        if now >= deadline:
            attempt = ExamAttempt.objects.select_for_update().filter(
                exam=exam, student=student
            ).first()
            if attempt is None:
                raise ExamWorkflowError("exam_window_closed", "The exam participation window has ended.", 409)
            created = False
        else:
            attempt, created = ExamAttempt.objects.get_or_create(
                exam=exam,
                student=student,
                defaults={
                    "started_at": now,
                    "deadline_at": deadline,
                    "status": ExamAttempt.Status.IN_PROGRESS,
                },
            )
        if not created:
            if attempt.status != ExamAttempt.Status.IN_PROGRESS:
                raise ExamWorkflowError("exam_attempt_submitted", "This exam attempt has already been submitted.", 409)
            if now >= attempt.deadline_at:
                attempt.status = ExamAttempt.Status.SUBMITTED
                attempt.submitted_at = attempt.deadline_at
                attempt.save(update_fields=["status", "submitted_at"])
                _auto_grade_submitted_attempt(attempt)
                expired_attempt = True
    # Raise only after leaving atomic: otherwise the expiry state would roll back.
    if expired_attempt:
        raise ExamWorkflowError("exam_attempt_expired", "The exam attempt has expired.", 409)
    return attempt, created


def save_exam_answer(attempt_id, student, question_id, choice_id=None, answer_text="", now=None):
    now = now or timezone.now()
    with transaction.atomic():
        attempt = ExamAttempt.objects.select_for_update().select_related("exam").filter(
            pk=attempt_id, student=student
        ).first()
        if attempt is None:
            raise ExamWorkflowError("attempt_not_found", "Exam attempt was not found.", 404)
        if attempt.status != ExamAttempt.Status.IN_PROGRESS:
            raise ExamWorkflowError("attempt_submitted", "Answers cannot be changed after submission.", 409)
        if now >= attempt.deadline_at:
            attempt.status = ExamAttempt.Status.SUBMITTED
            attempt.submitted_at = attempt.deadline_at
            attempt.save(update_fields=["status", "submitted_at"])
            _auto_grade_submitted_attempt(attempt)
            return None, True
        question = ExamQuestion.objects.filter(pk=question_id, exam_id=attempt.exam_id).first()
        if question is None:
            raise ExamWorkflowError("question_not_found", "Question does not belong to this exam.", 404)
        choice = None
        if question.question_type in (
            ExamQuestion.QuestionType.SINGLE_CHOICE,
            ExamQuestion.QuestionType.TRUE_FALSE,
        ):
            if choice_id in (None, "") or answer_text:
                raise ExamWorkflowError("invalid_answer", "Select one answer choice for this question.")
            choice = ExamChoice.objects.filter(pk=choice_id, question=question).first()
            if choice is None:
                raise ExamWorkflowError("invalid_choice", "The selected choice is not valid for this question.")
        else:
            if choice_id not in (None, "") or not isinstance(answer_text, str) or not answer_text.strip():
                raise ExamWorkflowError("invalid_answer", "Enter a text answer for this question.")
        answer, _ = ExamAnswer.objects.update_or_create(
            attempt=attempt,
            question=question,
            defaults={"choice": choice, "answer_text": answer_text.strip() if answer_text else ""},
        )
        return answer, False


def _auto_grade_submitted_attempt(attempt):
    questions = list(attempt.exam.questions.prefetch_related("choices").order_by("order", "pk"))
    answers = {item.question_id: item for item in attempt.answers.select_related("choice")}
    maximum = sum((question.points for question in questions), start=0)
    earned = 0
    manual_answers = []
    for question in questions:
        answer = answers.get(question.pk)
        if question.question_type in (
            ExamQuestion.QuestionType.SINGLE_CHOICE,
            ExamQuestion.QuestionType.TRUE_FALSE,
        ):
            points = question.points if answer and answer.choice and answer.choice.is_correct else 0
            if answer:
                answer.awarded_points = points
                ExamAnswer.objects.filter(pk=answer.pk).update(awarded_points=points)
            earned += points
        elif answer and answer.answer_text.strip():
            manual_answers.append(answer)
        else:
            if answer:
                answer.awarded_points = 0
                ExamAnswer.objects.filter(pk=answer.pk).update(awarded_points=0)
    attempt.max_points = maximum
    attempt.earned_points = earned
    if manual_answers:
        attempt.grading_status = ExamAttempt.GradingStatus.MANUAL_REVIEW
        attempt.graded_at = None
        attempt.graded_by = None
    else:
        attempt.grading_status = ExamAttempt.GradingStatus.GRADED
        attempt.graded_at = timezone.now()
        attempt.graded_by = None
    ExamAttempt.objects.filter(pk=attempt.pk).update(
        max_points=attempt.max_points,
        earned_points=attempt.earned_points,
        grading_status=attempt.grading_status,
        graded_at=attempt.graded_at,
        graded_by=attempt.graded_by,
    )


def submit_exam_attempt(attempt_id, student, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        attempt = ExamAttempt.objects.select_for_update().select_related("exam").filter(
            pk=attempt_id, student=student
        ).first()
        if attempt is None:
            raise ExamWorkflowError("attempt_not_found", "Exam attempt was not found.", 404)
        if attempt.status == ExamAttempt.Status.SUBMITTED:
            return attempt
        expired = now >= attempt.deadline_at
        if not expired:
            missing = ExamQuestion.objects.filter(
                exam_id=attempt.exam_id, is_required=True
            ).exclude(answers__attempt=attempt).exists()
            if missing:
                raise ExamWorkflowError("required_answers_missing", "Answer all required questions before submission.")
        attempt.status = ExamAttempt.Status.SUBMITTED
        attempt.submitted_at = attempt.deadline_at if expired else now
        attempt.save(update_fields=["status", "submitted_at"])
        _auto_grade_submitted_attempt(attempt)
        return attempt


def grade_exam_attempt(attempt_id, actor, grades):
    if not isinstance(grades, list):
        raise ExamWorkflowError("invalid_grades", "grades must be a list.")
    with transaction.atomic():
        attempt = ExamAttempt.objects.select_for_update().select_related("exam").filter(pk=attempt_id).first()
        if attempt is None:
            raise ExamWorkflowError("attempt_not_found", "Exam attempt was not found.", 404)
        if attempt.status != ExamAttempt.Status.SUBMITTED:
            raise ExamWorkflowError("attempt_not_submitted", "Only submitted attempts can be graded.", 409)
        if attempt.grading_status == ExamAttempt.GradingStatus.GRADED:
            raise ExamWorkflowError("attempt_already_graded", "This attempt has already been graded.", 409)
        manual_answers = list(
            attempt.answers.select_related("question").filter(
                question__question_type__in=[
                    ExamQuestion.QuestionType.SHORT_ANSWER,
                    ExamQuestion.QuestionType.ESSAY,
                ],
                answer_text__gt="",
            )
        )
        expected_ids = {answer.pk for answer in manual_answers}
        submitted = {}
        for item in grades:
            if not isinstance(item, dict):
                raise ExamWorkflowError("invalid_grades", "Each grade must be an object.")
            answer_id = item.get("answer_id")
            if isinstance(answer_id, bool):
                raise ExamWorkflowError("invalid_grades", "answer_id must be a positive integer.")
            try:
                answer_id = int(answer_id)
            except (TypeError, ValueError):
                raise ExamWorkflowError("invalid_grades", "answer_id must be a positive integer.")
            if answer_id in submitted:
                raise ExamWorkflowError("invalid_grades", "Duplicate answer_id.")
            submitted[answer_id] = item
        if set(submitted) != expected_ids:
            raise ExamWorkflowError("incomplete_manual_grading", "Grade every submitted text answer exactly once.")
        total = sum(
            (answer.awarded_points or 0 for answer in attempt.answers.exclude(pk__in=expected_ids)),
            start=0,
        )
        for answer in manual_answers:
            item = submitted[answer.pk]
            try:
                points = Decimal(str(item.get("points")))
            except (InvalidOperation, TypeError, ValueError):
                raise ExamWorkflowError("invalid_points", "Awarded points must be a valid decimal.")
            if not points.is_finite() or points < 0 or points > answer.question.points:
                raise ExamWorkflowError("invalid_points", "Awarded points must be between zero and the question maximum.")
            feedback = item.get("feedback", "")
            if not isinstance(feedback, str) or len(feedback) > 4000:
                raise ExamWorkflowError("invalid_feedback", "Feedback must be text of at most 4000 characters.")
            answer.awarded_points = points.quantize(Decimal("0.01"))
            answer.feedback = feedback.strip()
            ExamAnswer.objects.filter(pk=answer.pk).update(
                awarded_points=answer.awarded_points, feedback=answer.feedback,
            )
            total += answer.awarded_points
        attempt.earned_points = total
        attempt.grading_status = ExamAttempt.GradingStatus.GRADED
        attempt.graded_at = timezone.now()
        attempt.graded_by = actor
        ExamAttempt.objects.filter(pk=attempt.pk).update(
            earned_points=attempt.earned_points,
            grading_status=attempt.grading_status,
            graded_at=attempt.graded_at,
            graded_by=attempt.graded_by,
        )
        return attempt


def student_attempt_payload(attempt):
    graded = attempt.grading_status == ExamAttempt.GradingStatus.GRADED
    answers = {answer.question_id: answer for answer in attempt.answers.select_related("choice")}
    questions = []
    for question in attempt.exam.questions.prefetch_related("choices").order_by("order", "pk"):
        answer = answers.get(question.pk)
        questions.append({
            "id": question.pk,
            "prompt": question.prompt,
            "type": question.question_type,
            "points": str(question.points),
            "order": question.order,
            "required": question.is_required,
            "choices": [
                {"id": choice.pk, "text": choice.text, "order": choice.order}
                for choice in question.choices.all()
            ],
            "answer": {
                "choice_id": answer.choice_id,
                "text": answer.answer_text,
                "awarded_points": str(answer.awarded_points) if graded and answer.awarded_points is not None else None,
                "feedback": answer.feedback if graded else "",
            } if answer else None,
        })
    return {
        "id": attempt.pk,
        "exam_id": attempt.exam_id,
        "status": attempt.status,
        "grading_status": attempt.grading_status,
        "earned_points": str(attempt.earned_points) if graded and attempt.earned_points is not None else None,
        "max_points": str(attempt.max_points) if attempt.max_points is not None else None,
        "graded_at": attempt.graded_at.isoformat() if graded and attempt.graded_at else None,
        "started_at": attempt.started_at.isoformat(),
        "deadline_at": attempt.deadline_at.isoformat(),
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "questions": questions,
    }

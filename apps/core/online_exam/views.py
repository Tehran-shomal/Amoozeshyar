from django.db.models import OuterRef, Q, Subquery
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.core.accounts.services import current_student
from apps.core.api import APIError, error_response, read_json
from apps.core.models import CourseOffering, Enrollment, Exam, ExamAttempt, Grade


def _student(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


@require_GET
def exams_view(request):
    student, error = _student(request)
    if error:
        return error

    # The portal's canonical exam schedule is stored on CourseOffering. The
    # legacy Exam table may optionally override the date and provide a type.
    enrollments = Enrollment.objects.filter(student=student).filter(
        Q(status__isnull=True)
        | ~Q(status__code__iexact="dropped")
        & ~Q(status__code__iexact="cancelled")
        & ~Q(status__code__iexact="canceled")
    )
    offerings = CourseOffering.objects.filter(
        pk__in=enrollments.values("offering_id")
    ).select_related("lesson", "teacher__person", "term", "classroom").order_by(
        "exam_date", "exam_time", "lesson__lesson_code"
    )
    exam_records = Exam.objects.filter(
        offering__in=offerings
    ).select_related("exam_type").order_by("exam_date", "pk")
    exams_by_offering = {}
    for exam in exam_records:
        exams_by_offering.setdefault(exam.offering_id, []).append(exam)

    rows = []
    for offering in offerings:
        explicit_exams = exams_by_offering.get(offering.pk, [])
        if explicit_exams:
            schedule_rows = [(exam, exam.exam_date) for exam in explicit_exams]
        elif offering.exam_date is not None:
            schedule_rows = [(None, offering.exam_date)]
        else:
            schedule_rows = []

        for explicit_exam, exam_date in schedule_rows:
            rows.append({
                "id": explicit_exam.pk if explicit_exam else offering.pk,
                "offering_id": offering.pk,
                "course": offering.lesson.title,
                "teacher": offering.teacher.person.full_name,
                "term": offering.term.term_code,
                "date": exam_date.isoformat(),
                "time": offering.exam_time.isoformat() if offering.exam_time else None,
                "classroom": f"{offering.classroom.building_name} - {offering.classroom.room_number}",
                "type": ({"code": explicit_exam.exam_type.code, "label": explicit_exam.exam_type.label}
                         if explicit_exam and explicit_exam.exam_type_id else None),
                "is_published": bool(explicit_exam and explicit_exam.is_published),
                "starts_at": explicit_exam.starts_at.isoformat() if explicit_exam and explicit_exam.starts_at else None,
                "duration_minutes": explicit_exam.duration_minutes if explicit_exam else None,
            })
    rows.sort(key=lambda row: (row["date"], row["time"] or "", row["course"]))
    return JsonResponse({"exams": rows})


@require_GET
def results_view(request):
    student, error = _student(request)
    if error:
        return error
    latest_grade_id = Grade.objects.filter(
        enrollment_id=OuterRef("enrollment_id")
    ).order_by("-pk").values("pk")[:1]
    grades = Grade.objects.filter(
        enrollment__student=student,
        pk=Subquery(latest_grade_id),
        status=Grade.Status.FINALIZED,
    ).select_related(
        "enrollment__offering__lesson", "enrollment__offering__term"
    ).order_by("-enrollment__offering__term__start_date", "enrollment__offering__lesson__title")
    rows = [{
        "id": grade.pk,
        "course": grade.enrollment.offering.lesson.title,
        "term": grade.enrollment.offering.term.term_code,
        "score": str(grade.score) if grade.score is not None else None,
    } for grade in grades]
    exam_attempts = ExamAttempt.objects.filter(
        student=student,
        status=ExamAttempt.Status.SUBMITTED,
        grading_status=ExamAttempt.GradingStatus.GRADED,
    ).select_related(
        "exam__offering__lesson", "exam__offering__term"
    ).order_by("-submitted_at", "-pk")
    exam_results = [{
        "attempt_id": attempt.pk,
        "course": attempt.exam.offering.lesson.title,
        "term": attempt.exam.offering.term.term_code,
        "exam_date": attempt.exam.exam_date.isoformat(),
        "earned_points": str(attempt.earned_points),
        "max_points": str(attempt.max_points),
        "graded_at": attempt.graded_at.isoformat() if attempt.graded_at else None,
    } for attempt in exam_attempts]
    return JsonResponse({"results": rows, "exam_results": exam_results})


# Administrative and assigned-teacher management for explicit Exam rows.
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST, require_http_methods
from apps.core.accounts.services import current_account_role
from apps.core.models import Constant, Teacher


def _exam_manager(request, offering):
    if request.user.is_superuser or current_account_role(request) == "admin":
        return True
    teacher = Teacher.objects.filter(person=request.user).first()
    return teacher is not None and teacher.pk == offering.teacher_id


def _exam_payload(exam):
    return {
        "id": exam.pk,
        "offering_id": exam.offering_id,
        "course": exam.offering.lesson.title,
        "teacher_id": exam.offering.teacher_id,
        "exam_date": exam.exam_date.isoformat(),
        "exam_type": ({"id": exam.exam_type_id, "code": exam.exam_type.code, "label": exam.exam_type.label} if exam.exam_type_id else None),
        "starts_at": exam.starts_at.isoformat() if exam.starts_at else None,
        "duration_minutes": exam.duration_minutes,
        "is_published": exam.is_published,
    }


def _exam_values(request, payload, instance=None):
    offering_id = payload.get("offering_id", instance.offering_id if instance else None)
    if isinstance(offering_id, bool):
        raise APIError("invalid_offering", "offering_id must be a positive integer.")
    try:
        offering_id = int(offering_id)
    except (TypeError, ValueError):
        raise APIError("invalid_offering", "offering_id must be a positive integer.")
    if offering_id <= 0:
        raise APIError("invalid_offering", "offering_id must be a positive integer.")
    offering = get_object_or_404(CourseOffering.objects.select_related("teacher"), pk=offering_id)
    if not _exam_manager(request, offering):
        raise APIError("permission_denied", "Only the assigned teacher or an administrator can manage this exam.", 403)
    raw_date = payload.get("exam_date", instance.exam_date.isoformat() if instance else None)
    exam_date = parse_date(raw_date) if isinstance(raw_date, str) else None
    if exam_date is None:
        raise APIError("invalid_exam_date", "exam_date must use YYYY-MM-DD format.")
    exam_type = instance.exam_type if instance else None
    if "exam_type_id" in payload:
        type_id = payload["exam_type_id"]
        if type_id in (None, ""):
            exam_type = None
        else:
            if isinstance(type_id, bool):
                raise APIError("invalid_exam_type", "exam_type_id must identify an active exam_type constant.")
            try:
                type_id = int(type_id)
            except (TypeError, ValueError):
                raise APIError("invalid_exam_type", "exam_type_id must identify an active exam_type constant.")
            exam_type = Constant.objects.filter(pk=type_id, category="exam_type", is_active=True).first()
            if exam_type is None:
                raise APIError("invalid_exam_type", "The selected exam type is unavailable.")
    from django.utils.dateparse import parse_datetime

    raw_start = payload.get("starts_at", instance.starts_at.isoformat() if instance and instance.starts_at else None)
    starts_at = parse_datetime(raw_start) if isinstance(raw_start, str) else None
    if raw_start and (starts_at is None or timezone.is_naive(starts_at)):
        raise APIError("invalid_exam_start", "starts_at must be an ISO-8601 datetime with timezone.")
    raw_duration = payload.get("duration_minutes", instance.duration_minutes if instance else None)
    if raw_duration in (None, ""):
        duration_minutes = None
    else:
        if isinstance(raw_duration, bool):
            raise APIError("invalid_exam_duration", "duration_minutes must be a positive integer.")
        if isinstance(raw_duration, int):
            duration_minutes = raw_duration
        elif isinstance(raw_duration, str) and raw_duration.strip().isdigit():
            duration_minutes = int(raw_duration.strip())
        else:
            raise APIError("invalid_exam_duration", "duration_minutes must be a positive integer.")
        if duration_minutes <= 0 or duration_minutes > 32767:
            raise APIError("invalid_exam_duration", "duration_minutes must be between 1 and 32767.")
    return {
        "offering": offering,
        "exam_date": exam_date,
        "exam_type": exam_type,
        "starts_at": starts_at,
        "duration_minutes": duration_minutes,
    }


@require_GET
def manage_exams_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    teacher = Teacher.objects.filter(person=request.user).first()
    is_admin = request.user.is_superuser or current_account_role(request) == "admin"
    if not is_admin and teacher is None:
        return error_response("permission_denied", "Only a teacher or administrator can access exam management.", 403)
    rows = Exam.objects.select_related("offering__lesson", "offering__teacher", "exam_type")
    if not is_admin:
        rows = rows.filter(offering__teacher=teacher)
    return JsonResponse({"exams": [_exam_payload(row) for row in rows.order_by("exam_date", "pk")]})


@require_POST
def create_exam_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        payload = read_json(request)
        exam = Exam.objects.create(**_exam_values(request, payload))
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"exam": _exam_payload(exam)}, status=201)


@require_http_methods(["PATCH", "PUT"])
def update_exam_view(request, exam_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    exam = get_object_or_404(Exam.objects.select_related("offering__teacher", "exam_type"), pk=exam_id)
    if exam.is_published:
        return error_response("exam_published", "Published exam settings cannot be changed.", 409)
    try:
        payload = read_json(request)
        values = _exam_values(request, payload, instance=exam)
        for key, value in values.items():
            setattr(exam, key, value)
        exam.save()
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"exam": _exam_payload(exam)})


@require_http_methods(["DELETE"])
def delete_exam_view(request, exam_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    exam = get_object_or_404(Exam.objects.select_related("offering__teacher"), pk=exam_id)
    if not _exam_manager(request, exam.offering):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can delete this exam.", 403)
    if exam.is_published or exam.attempts.exists():
        return error_response("exam_locked", "Published exams or exams with attempts cannot be deleted.", 409)
    exam.delete()
    return JsonResponse({"deleted": True})



# Virtual-exam question authoring and student participation.
from decimal import Decimal, InvalidOperation
from django.db import IntegrityError, transaction
from apps.core.models import ExamAnswer, ExamAttempt, ExamChoice, ExamQuestion
from apps.core.online_exam.services import (
    ExamWorkflowError, publish_exam, start_exam_attempt, save_exam_answer,
    submit_exam_attempt, student_attempt_payload, grade_exam_attempt,
)


def _workflow_error(exc):
    return error_response(exc.code, exc.message, exc.status)


def _question_admin_payload(question):
    return {
        "id": question.pk,
        "prompt": question.prompt,
        "question_type": question.question_type,
        "points": str(question.points),
        "order": question.order,
        "is_required": question.is_required,
        "choices": [{
            "id": choice.pk, "text": choice.text, "order": choice.order,
            "is_correct": choice.is_correct,
        } for choice in question.choices.all()],
    }


@require_http_methods(["GET", "POST"])
def manage_exam_questions_view(request, exam_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    exam = get_object_or_404(
        Exam.objects.select_related("offering__teacher"), pk=exam_id
    )
    if not _exam_manager(request, exam.offering):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can manage exam questions.", 403)
    if request.method == "GET":
        questions = exam.questions.prefetch_related("choices").order_by("order", "pk")
        return JsonResponse({"questions": [_question_admin_payload(item) for item in questions]})
    if exam.is_published:
        return error_response("exam_published", "Questions cannot be changed after publication.", 409)
    try:
        payload = read_json(request)
        prompt = payload.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise APIError("invalid_question", "Question prompt is required.")
        question_type = payload.get("question_type")
        if question_type not in dict(ExamQuestion.QuestionType.choices):
            raise APIError("invalid_question_type", "Unsupported question type.")
        try:
            points = Decimal(str(payload.get("points")))
            if not points.is_finite() or points <= 0:
                raise InvalidOperation
        except (InvalidOperation, TypeError, ValueError):
            raise APIError("invalid_question_points", "Question points must be a positive decimal.")
        raw_order = payload.get("order", exam.questions.count() + 1)
        if isinstance(raw_order, bool):
            raise APIError("invalid_question_order", "Question order must be a positive integer.")
        if isinstance(raw_order, int):
            order = raw_order
        elif isinstance(raw_order, str) and raw_order.strip().isdigit():
            order = int(raw_order.strip())
        else:
            raise APIError("invalid_question_order", "Question order must be a positive integer.")
        if order <= 0 or order > 32767:
            raise APIError("invalid_question_order", "Question order must be a positive integer.")
        required = payload.get("is_required", True)
        if not isinstance(required, bool):
            raise APIError("invalid_question", "is_required must be a boolean.")
        raw_choices = payload.get("choices", [])
        if not isinstance(raw_choices, list):
            raise APIError("invalid_choices", "choices must be a list.")
        choice_types = (
            ExamQuestion.QuestionType.SINGLE_CHOICE,
            ExamQuestion.QuestionType.TRUE_FALSE,
        )
        if question_type in choice_types:
            expected_count = 2 if question_type == ExamQuestion.QuestionType.TRUE_FALSE else None
            if len(raw_choices) < 2 or (expected_count and len(raw_choices) != expected_count):
                raise APIError("invalid_choices", "Choice questions require at least two choices; true/false requires exactly two.")
            if sum(1 for item in raw_choices if isinstance(item, dict) and item.get("is_correct") is True) != 1:
                raise APIError("invalid_choices", "Exactly one choice must be marked correct.")
        elif raw_choices:
            raise APIError("unexpected_choices", "Text questions cannot contain answer choices.")
        for item in raw_choices:
            if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not item["text"].strip():
                raise APIError("invalid_choices", "Every choice must contain non-empty text.")
            if not isinstance(item.get("is_correct", False), bool):
                raise APIError("invalid_choices", "Choice correctness must be boolean.")
        with transaction.atomic():
            question = ExamQuestion(
                exam=exam, prompt=prompt.strip(), question_type=question_type,
                points=points, order=order, is_required=required,
            )
            question.full_clean()
            question.save()
            for index, item in enumerate(raw_choices, start=1):
                choice = ExamChoice(
                    question=question, text=item["text"].strip(),
                    order=index, is_correct=item.get("is_correct", False),
                )
                choice.full_clean()
                choice.save()
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    except ValidationError as exc:
        return error_response("invalid_question_data", "; ".join(exc.messages), 400)
    except IntegrityError:
        return error_response("question_order_conflict", "A question with this order already exists.", 409)
    return JsonResponse({"question": _question_admin_payload(question)}, status=201)


@require_POST
def publish_exam_view(request, exam_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    exam = get_object_or_404(Exam.objects.select_related("offering__teacher"), pk=exam_id)
    if not _exam_manager(request, exam.offering):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can publish this exam.", 403)
    try:
        published = publish_exam(exam, request.user)
    except ExamWorkflowError as exc:
        return _workflow_error(exc)
    return JsonResponse({"exam": _exam_payload(published)})


@require_POST
def start_exam_attempt_view(request, exam_id):
    student, error = _student(request)
    if error:
        return error
    try:
        attempt, created = start_exam_attempt(student, exam_id)
    except ExamWorkflowError as exc:
        return _workflow_error(exc)
    return JsonResponse({"attempt": student_attempt_payload(attempt)}, status=201 if created else 200)


@require_GET
def exam_attempt_detail_view(request, attempt_id):
    student, error = _student(request)
    if error:
        return error
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("exam"), pk=attempt_id, student=student
    )
    return JsonResponse({"attempt": student_attempt_payload(attempt)})


@require_POST
def save_exam_answer_view(request, attempt_id):
    student, error = _student(request)
    if error:
        return error
    try:
        payload = read_json(request)
        question_id = payload.get("question_id")
        if isinstance(question_id, bool):
            raise APIError("invalid_question", "question_id must be a positive integer.")
        try:
            question_id = int(question_id)
        except (TypeError, ValueError):
            raise APIError("invalid_question", "question_id must be a positive integer.")
        if question_id <= 0:
            raise APIError("invalid_question", "question_id must be a positive integer.")
        choice_id = payload.get("choice_id")
        if isinstance(choice_id, bool):
            raise APIError("invalid_choice", "choice_id must be a positive integer.")
        if choice_id not in (None, ""):
            if isinstance(choice_id, int):
                pass
            elif isinstance(choice_id, str) and choice_id.strip().isdigit():
                choice_id = int(choice_id.strip())
            else:
                raise APIError("invalid_choice", "choice_id must be a positive integer.")
            if choice_id <= 0:
                raise APIError("invalid_choice", "choice_id must be a positive integer.")
        answer_text = payload.get("answer_text", "")
        if not isinstance(answer_text, str):
            raise APIError("invalid_answer", "answer_text must be a string.")
        answer, expired = save_exam_answer(
            attempt_id, student, question_id, choice_id=choice_id,
            answer_text=answer_text,
        )
        if expired:
            return error_response("exam_deadline_passed", "The exam deadline has passed; the attempt was closed.", 409)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    except ExamWorkflowError as exc:
        return _workflow_error(exc)
    return JsonResponse({
        "answer": {
            "question_id": answer.question_id,
            "choice_id": answer.choice_id,
            "answer_text": answer.answer_text,
            "answered_at": answer.answered_at.isoformat(),
        }
    })


@require_POST
def submit_exam_attempt_view(request, attempt_id):
    student, error = _student(request)
    if error:
        return error
    try:
        attempt = submit_exam_attempt(attempt_id, student)
    except ExamWorkflowError as exc:
        return _workflow_error(exc)
    return JsonResponse({"attempt": student_attempt_payload(attempt)})


@require_GET
def manage_exam_attempts_view(request, exam_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    exam = get_object_or_404(Exam.objects.select_related("offering__teacher"), pk=exam_id)
    if not _exam_manager(request, exam.offering):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can review attempts.", 403)
    attempts = ExamAttempt.objects.filter(exam=exam, status=ExamAttempt.Status.SUBMITTED).select_related(
        "student__person", "graded_by"
    ).prefetch_related("answers__question").order_by("-submitted_at", "-pk")
    rows = []
    for attempt in attempts:
        rows.append({
            "id": attempt.pk,
            "student": {
                "id": attempt.student_id,
                "student_code": attempt.student.student_code,
                "full_name": attempt.student.person.full_name,
            },
            "status": attempt.status,
            "grading_status": attempt.grading_status,
            "started_at": attempt.started_at.isoformat(),
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "earned_points": str(attempt.earned_points) if attempt.grading_status == ExamAttempt.GradingStatus.GRADED else None,
            "max_points": str(attempt.max_points) if attempt.max_points is not None else None,
            "answers": [{
                "id": answer.pk,
                "question_id": answer.question_id,
                "prompt": answer.question.prompt,
                "question_type": answer.question.question_type,
                "max_points": str(answer.question.points),
                "answer_text": answer.answer_text,
                "awarded_points": str(answer.awarded_points) if answer.awarded_points is not None else None,
                "feedback": answer.feedback,
            } for answer in attempt.answers.all()],
        })
    return JsonResponse({"exam_id": exam.pk, "attempts": rows})


@require_POST
def grade_exam_attempt_view(request, attempt_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related("exam__offering__teacher"),
        pk=attempt_id,
    )
    if not _exam_manager(request, attempt.exam.offering):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can grade this attempt.", 403)
    try:
        payload = read_json(request)
        if set(payload) != {"grades"}:
            raise APIError("invalid_fields", "Only the grades field is accepted.")
        graded = grade_exam_attempt(attempt.pk, request.user, payload["grades"])
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    except ExamWorkflowError as exc:
        return _workflow_error(exc)
    from apps.core.accounts.audit import record_security_event
    from apps.core.accounts.services import current_user_account
    record_security_event(
        "exam_attempt_graded",
        request=request,
        actor=request.user,
        account=current_user_account(request),
        success=True,
        metadata={"attempt_id": graded.pk, "exam_id": graded.exam_id},
    )
    return JsonResponse({
        "attempt": {
            "id": graded.pk,
            "grading_status": graded.grading_status,
            "earned_points": str(graded.earned_points),
            "max_points": str(graded.max_points),
            "graded_at": graded.graded_at.isoformat() if graded.graded_at else None,
        }
    })

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.core.api import APIError, error_response, read_json
from apps.core.accounts.audit import record_security_event
from apps.core.accounts.permissions import account_role_required
from apps.core.accounts.services import current_student, current_user_account, role_codes_for
from apps.core.enrollment.services import active_enrollments
from apps.core.grading.services import notify_grade_change, refresh_student_academic_metrics
from apps.core.system_settings.reader import get_system_setting
from apps.core.models import (
    Constant,
    Enrollment,
    Grade,
    GradeAppeal,
    TeacherSurvey,
)


def _handle_error(error):
    return error_response(error.code, error.message, error.status_code)





def _grade_payload(grade):
    enrollment = grade.enrollment
    offering = enrollment.offering

    return {
        "id": grade.pk,
        "score": str(grade.score) if grade.score is not None else None,
        "status": grade.status,
        "finalized_at": grade.finalized_at.isoformat() if grade.finalized_at else None,
        "enrollment_id": enrollment.pk,
        "student": {
            "id": enrollment.student_id,
            "student_code": enrollment.student.student_code,
            "full_name": enrollment.student.person.full_name,
        },
        "lesson": {
            "id": offering.lesson_id,
            "code": offering.lesson.lesson_code,
            "title": offering.lesson.title,
        },
        "teacher": offering.teacher.person.full_name,
        "term_id": offering.term_id,
        "term_code": offering.term.term_code,
        "credits": offering.lesson.theory_units + offering.lesson.practical_units,
        "result": (
            "pending" if grade.score is None else
            "passed" if grade.score >= get_system_setting(
                "minimum_passing_grade", default=Decimal("10"), cast=Decimal
            ) else "failed"
        ),
    }


def _appeal_payload(appeal):
    return {
        "id": appeal.pk,
        "enrollment_id": appeal.enrollment_id,
        "lesson": appeal.enrollment.offering.lesson.title,
        "reason": appeal.appeal_reason,
        "appeal_date": appeal.appeal_date.isoformat(),
        "status": (
            {
                "code": appeal.appeal_status.code,
                "label": appeal.appeal_status.label,
            }
            if appeal.appeal_status_id
            else None
        ),
    }


def _survey_payload(survey):
    return {
        "id": survey.pk,
        "enrollment_id": survey.enrollment_id,
        "overall_rating": survey.overall_rating,
        "teaching_quality": survey.teaching_quality,
        "behavior": survey.behavior,
        "comment": survey.comment,
        "submitted_at": survey.submitted_at.isoformat(),
    }


def _owned_teacher_enrollment(request, enrollment_id):
    enrollment = (
        Enrollment.objects
        .select_related(
            "student__person",
            "offering__lesson",
            "offering__teacher__person",
            "offering__term",
            "status",
        )
        .filter(
            pk=enrollment_id,
            offering__teacher__person=request.user,
        )
        .first()
    )

    if enrollment is None:
        raise APIError(
            "enrollment_not_found",
            "Enrollment was not found for one of your course offerings.",
            404,
        )

    if not active_enrollments(
        Enrollment.objects.filter(pk=enrollment.pk)
    ).exists():
        raise APIError(
            "inactive_enrollment",
            "This enrollment is not active.",
            400,
        )

    return enrollment


def _owned_student_enrollment(request, enrollment_id, student_code=None):
    student = current_student(request.user, student_code)

    enrollment = (
        Enrollment.objects
        .select_related(
            "student",
            "offering__lesson",
            "offering__teacher__person",
            "offering__term",
            "status",
        )
        .filter(
            pk=enrollment_id,
            student=student,
        )
        .first()
    )

    if enrollment is None:
        raise APIError(
            "enrollment_not_found",
            "Enrollment was not found in your student record.",
            404,
        )

    if not active_enrollments(
        Enrollment.objects.filter(pk=enrollment.pk)
    ).exists():
        raise APIError(
            "inactive_enrollment",
            "This enrollment is not active.",
            400,
        )

    return enrollment


@require_GET
@account_role_required("student")
def my_grades_view(request):
    try:
        student = current_student(
            request.user,
            request.GET.get("student_code"),
        )

        active_enrollment_ids = active_enrollments(
            Enrollment.objects.filter(student=student)
        ).values("pk")
        latest_grade_id = Grade.objects.filter(
            enrollment_id=OuterRef("enrollment_id")
        ).order_by("-pk").values("pk")[:1]
        grades = (
            Grade.objects.filter(
                enrollment_id__in=active_enrollment_ids,
                pk__in=Subquery(latest_grade_id),
                status=Grade.Status.FINALIZED,
            )
            .select_related(
                "enrollment__student__person",
                "enrollment__offering__lesson",
                "enrollment__offering__teacher__person",
                "enrollment__offering__term",
                "enrollment__status",
            )
            .order_by(
                "-enrollment__offering__term__end_date",
                "enrollment__offering__lesson__lesson_code",
            )[:200]
        )

        grade_results = [_grade_payload(item) for item in grades]
        grouped_terms = {}
        for item in grade_results:
            term = grouped_terms.setdefault(item["term_id"], {
                "term_id": item["term_id"], "term_code": item["term_code"],
                "results": [], "credits": 0, "graded_credits": 0,
                "passed_units": 0, "_weighted_score": Decimal("0"),
                "_passed_lessons": set(),
            })
            term["results"].append(item)
            term["credits"] += item["credits"]
            if item["score"] is not None:
                term["graded_credits"] += item["credits"]
                term["_weighted_score"] += Decimal(item["score"]) * item["credits"]
            if item["result"] == "passed" and item["lesson"]["id"] not in term["_passed_lessons"]:
                term["_passed_lessons"].add(item["lesson"]["id"])
                term["passed_units"] += item["credits"]
        terms = []
        for term in grouped_terms.values():
            term["gpa"] = (
                str((term["_weighted_score"] / term["graded_credits"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                if term["graded_credits"] else None
            )
            del term["_weighted_score"]
            del term["_passed_lessons"]
            terms.append(term)

        return JsonResponse({
            "count": len(grade_results),
            "results": grade_results,
            "terms": terms,
            "academic_summary": {
                "total_gpa": str(student.total_gpa) if student.total_gpa is not None else None,
                "previous_term_gpa": str(student.previous_term_gpa) if student.previous_term_gpa is not None else None,
                "passed_units": student.passed_units,
                "is_on_probation": student.is_on_probation,
                "max_allowed_units": student.max_allowed_units,
            },
        })

    except APIError as error:
        return _handle_error(error)


@require_GET
@account_role_required("professor")
def offering_grades_view(request, offering_id):
    from apps.core.models import CourseOffering

    offering = (
        CourseOffering.objects
        .filter(
            pk=offering_id,
            teacher__person=request.user,
        )
        .select_related("lesson", "term")
        .first()
    )

    if offering is None:
        return error_response(
            "offering_not_found",
            "Course offering was not found.",
            404,
        )

    enrollments = (
        active_enrollments(
            Enrollment.objects.filter(offering=offering)
        )
        .select_related("student__person")
        .order_by("student__student_code")[:200]
    )

    # Multiple legacy grade rows may exist for one enrollment. Always expose
    # the latest row, matching the student transcript and academic metrics.
    grade_map = {}
    for grade in Grade.objects.filter(
        enrollment__in=enrollments
    ).order_by("-pk"):
        grade_map.setdefault(grade.enrollment_id, grade)

    results = []

    for enrollment in enrollments:
        grade = grade_map.get(enrollment.pk)

        results.append({
            "enrollment_id": enrollment.pk,
            "student": {
                "id": enrollment.student_id,
                "student_code": enrollment.student.student_code,
                "full_name": enrollment.student.person.full_name,
            },
            "grade": (
                _grade_payload(grade)
                if grade is not None
                else None
            ),
        })

    return JsonResponse({
        "offering_id": offering.pk,
        "lesson": offering.lesson.title,
        "count": len(results),
        "results": results,
    })


@require_http_methods(["PUT", "PATCH"])
@account_role_required("professor")
def set_grade_view(request, enrollment_id):
    try:
        payload = read_json(request)

        if "score" not in payload:
            raise APIError(
                "score_required",
                "The score field is required.",
            )

        raw_score = payload["score"]

        if isinstance(raw_score, bool):
            raise APIError("invalid_score", "Score must be a number.")

        try:
            score = Decimal(str(raw_score))
        except (InvalidOperation, TypeError, ValueError):
            raise APIError("invalid_score", "Score must be a valid number.")

        if not score.is_finite() or score < 0 or score > 20:
            raise APIError(
                "invalid_score",
                "Score must be between 0 and 20.",
            )

        with transaction.atomic():
            enrollment = _owned_teacher_enrollment(
                request,
                enrollment_id,
            )

            # Lock the enrollment to prevent concurrent duplicate grades.
            locked_enrollment = (
                Enrollment.objects
                .select_for_update()
                .get(pk=enrollment.pk)
            )

            grade = (
                Grade.objects
                .select_for_update()
                .filter(enrollment=locked_enrollment)
                .order_by("-pk")
                .first()
            )

            if grade is None:
                grade = Grade(enrollment=locked_enrollment)
            elif grade.status == Grade.Status.FINALIZED:
                raise APIError(
                    "grade_already_finalized",
                    "A finalized grade can only be changed by an education officer or administrator.",
                    409,
                )

            grade.score = score.quantize(Decimal("0.01"))
            grade.status = Grade.Status.DRAFT

            try:
                grade.full_clean()
                grade.save()
                student_metrics = refresh_student_academic_metrics(locked_enrollment.student_id)
            except ValidationError as error:
                raise APIError(
                    "grade_validation_error",
                    str(error),
                ) from error

        record_security_event(
            "grade_saved",
            request=request,
            actor=request.user,
            account=current_user_account(request),
            success=True,
            metadata={
                "enrollment_id": locked_enrollment.pk,
                "grade_id": grade.pk,
                "grade_status": grade.status,
            },
        )

        return JsonResponse({
            "message": "Grade saved successfully.",
            "grade": _grade_payload(grade),
            "academic_metrics": {
                "total_gpa": str(student_metrics.total_gpa) if student_metrics.total_gpa is not None else None,
                "previous_term_gpa": str(student_metrics.previous_term_gpa) if student_metrics.previous_term_gpa is not None else None,
                "passed_units": student_metrics.passed_units,
                "is_on_probation": student_metrics.is_on_probation,
                "max_allowed_units": student_metrics.max_allowed_units,
            },
        })

    except APIError as error:
        return _handle_error(error)


@require_POST
@account_role_required("professor")
def finalize_grade_view(request, enrollment_id):
    """Publish the latest draft grade for a professor-owned enrollment."""
    try:
        with transaction.atomic():
            enrollment = _owned_teacher_enrollment(request, enrollment_id)
            locked_enrollment = Enrollment.objects.select_for_update().get(pk=enrollment.pk)
            grade = (
                Grade.objects.select_for_update()
                .filter(enrollment=locked_enrollment)
                .order_by("-pk")
                .first()
            )
            if grade is None or grade.score is None:
                raise APIError(
                    "grade_not_ready",
                    "A draft grade with a score is required before finalization.",
                    409,
                )
            if grade.status == Grade.Status.FINALIZED:
                return JsonResponse({
                    "message": "Grade is already finalized.",
                    "grade": _grade_payload(grade),
                })
            grade.status = Grade.Status.FINALIZED
            grade.finalized_at = timezone.now()
            grade.finalized_by = current_user_account(request)
            grade.full_clean()
            grade.save(update_fields=["status", "finalized_at", "finalized_by"])
            student_metrics = refresh_student_academic_metrics(locked_enrollment.student_id)

        record_security_event(
            "grade_finalized",
            request=request,
            actor=request.user,
            account=current_user_account(request),
            success=True,
            metadata={
                "enrollment_id": locked_enrollment.pk,
                "grade_id": grade.pk,
            },
        )
        transaction.on_commit(lambda grade_id=grade.pk: notify_grade_change(grade_id))
        return JsonResponse({
            "message": "Grade finalized successfully.",
            "grade": _grade_payload(grade),
            "academic_metrics": {
                "total_gpa": str(student_metrics.total_gpa) if student_metrics.total_gpa is not None else None,
                "previous_term_gpa": str(student_metrics.previous_term_gpa) if student_metrics.previous_term_gpa is not None else None,
                "passed_units": student_metrics.passed_units,
            },
        })
    except APIError as error:
        return _handle_error(error)
    except ValidationError as error:
        return error_response("grade_validation_error", str(error), 400)


@require_http_methods(["PUT", "PATCH"])
@account_role_required("education_officer", "admin")
def override_final_grade_view(request, enrollment_id):
    """Allow authorized education management to correct a finalized grade with an audit reason."""
    try:
        payload = read_json(request)
        if set(payload) != {"score", "reason"}:
            raise APIError("invalid_fields", "Only score and reason are accepted.")
        raw_score = payload.get("score")
        if isinstance(raw_score, bool):
            raise APIError("invalid_score", "Score must be a number between 0 and 20.")
        try:
            score = Decimal(str(raw_score))
        except (InvalidOperation, TypeError, ValueError):
            raise APIError("invalid_score", "Score must be a valid number between 0 and 20.")
        if not score.is_finite() or score < 0 or score > 20:
            raise APIError("invalid_score", "Score must be between 0 and 20.")
        reason = payload.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000:
            raise APIError("reason_required", "A correction reason of 1 to 1000 characters is required.")

        with transaction.atomic():
            enrollment = (
                Enrollment.objects.select_related("student")
                .filter(pk=enrollment_id)
                .first()
            )
            if enrollment is None or not active_enrollments(Enrollment.objects.filter(pk=enrollment_id)).exists():
                raise APIError("enrollment_not_found", "An active enrollment was not found.", 404)
            locked_enrollment = Enrollment.objects.select_for_update().get(pk=enrollment_id)
            grade = (
                Grade.objects.select_for_update()
                .filter(enrollment=locked_enrollment)
                .order_by("-pk")
                .first()
            )
            if grade is None or grade.status != Grade.Status.FINALIZED:
                raise APIError("finalized_grade_required", "Only a finalized grade can be corrected.", 409)
            grade.score = score.quantize(Decimal("0.01"))
            grade.finalized_at = timezone.now()
            grade.finalized_by = current_user_account(request)
            grade.full_clean()
            grade.save(update_fields=["score", "finalized_at", "finalized_by"])
            metrics = refresh_student_academic_metrics(locked_enrollment.student_id)

        record_security_event(
            "grade_overridden",
            request=request,
            actor=request.user,
            account=current_user_account(request),
            success=True,
            metadata={
                "enrollment_id": locked_enrollment.pk,
                "grade_id": grade.pk,
                "reason": reason.strip(),
            },
        )
        transaction.on_commit(lambda grade_id=grade.pk: notify_grade_change(grade_id, correction=True))
        return JsonResponse({
            "message": "Finalized grade corrected successfully.",
            "grade": _grade_payload(grade),
            "academic_metrics": {
                "total_gpa": str(metrics.total_gpa) if metrics.total_gpa is not None else None,
                "previous_term_gpa": str(metrics.previous_term_gpa) if metrics.previous_term_gpa is not None else None,
                "passed_units": metrics.passed_units,
            },
        })
    except APIError as error:
        return _handle_error(error)
    except ValidationError as error:
        return error_response("grade_validation_error", str(error), 400)


@require_POST
@account_role_required("student")
def create_grade_appeal_view(request, enrollment_id):
    try:
        payload = read_json(request)
        reason = payload.get("appeal_reason")

        if not isinstance(reason, str) or not reason.strip():
            raise APIError(
                "appeal_reason_required",
                "A non-empty appeal_reason is required.",
            )

        with transaction.atomic():
            enrollment = _owned_student_enrollment(
                request,
                enrollment_id,
                payload.get("student_code"),
            )

            latest_grade_id = Grade.objects.filter(
                enrollment=enrollment,
            ).order_by("-pk").values("pk")[:1]
            grade_exists = Grade.objects.filter(
                pk=Subquery(latest_grade_id),
                score__isnull=False,
                status=Grade.Status.FINALIZED,
            ).exists()

            if not grade_exists:
                raise APIError(
                    "grade_not_available",
                    "A grade must be published before submitting an appeal.",
                    400,
                )

            appeal_status = (
                Constant.objects.filter(
                    category="appeal_status",
                    code="submitted",
                    is_active=True,
                ).first()
                or Constant.objects.filter(
                    category="appeal_status",
                    code="pending",
                    is_active=True,
                ).first()
            )

            if appeal_status is None:
                raise APIError(
                    "appeal_status_unavailable",
                    "No active initial grade appeal status is configured.",
                    500,
                )

            appeal = GradeAppeal.objects.create(
                enrollment=enrollment,
                appeal_reason=reason.strip(),
                appeal_date=timezone.now(),
                appeal_status=appeal_status,
            )

            appeal = GradeAppeal.objects.select_related(
                "enrollment__offering__lesson",
                "appeal_status",
            ).get(pk=appeal.pk)

        return JsonResponse({
            "message": "Grade appeal submitted successfully.",
            "appeal": _appeal_payload(appeal),
        }, status=201)

    except APIError as error:
        return _handle_error(error)


@require_GET
@account_role_required("student")
def my_grade_appeals_view(request):
    try:
        student = current_student(
            request.user,
            request.GET.get("student_code"),
        )

        appeals = (
            GradeAppeal.objects
            .filter(enrollment__student=student)
            .select_related(
                "enrollment__offering__lesson",
                "appeal_status",
            )
            .order_by("-appeal_date")[:200]
        )

        return JsonResponse({
            "count": len(appeals),
            "results": [_appeal_payload(item) for item in appeals],
        })

    except APIError as error:
        return _handle_error(error)


@require_POST
@account_role_required("student")
def create_teacher_survey_view(request, enrollment_id):
    try:
        payload = read_json(request)

        def rating_value(field, required=False):
            value = payload.get(field)

            if value is None and not required:
                return None

            if isinstance(value, bool):
                raise APIError(
                    "invalid_rating",
                    f"{field} must be an integer between 1 and 5.",
                )

            try:
                parsed = int(value)
            except (TypeError, ValueError):
                raise APIError(
                    "invalid_rating",
                    f"{field} must be an integer between 1 and 5.",
                )

            if str(parsed) != str(value).strip() or not 1 <= parsed <= 5:
                raise APIError(
                    "invalid_rating",
                    f"{field} must be an integer between 1 and 5.",
                )

            return parsed

        overall_rating = rating_value("overall_rating", required=True)
        teaching_quality = rating_value("teaching_quality")
        behavior = rating_value("behavior")

        comment = payload.get("comment", "")
        if not isinstance(comment, str):
            raise APIError(
                "invalid_comment",
                "Comment must be a string.",
            )

        with transaction.atomic():
            enrollment = _owned_student_enrollment(
                request,
                enrollment_id,
                payload.get("student_code"),
            )

            # Lock the enrollment before checking for an existing survey.
            locked_enrollment = Enrollment.objects.select_for_update().get(
                pk=enrollment.pk,
            )

            if TeacherSurvey.objects.filter(
                enrollment=locked_enrollment,
            ).exists():
                raise APIError(
                    "survey_already_submitted",
                    "A survey has already been submitted for this course.",
                    409,
                )

            survey = TeacherSurvey(
                enrollment=locked_enrollment,
                overall_rating=overall_rating,
                teaching_quality=teaching_quality,
                behavior=behavior,
                comment=comment.strip(),
            )

            try:
                survey.full_clean()
                survey.save()
            except ValidationError as error:
                raise APIError(
                    "survey_validation_error",
                    str(error),
                ) from error

        return JsonResponse({
            "message": "Teacher survey submitted successfully.",
            "survey": _survey_payload(survey),
        }, status=201)

    except APIError as error:
        return _handle_error(error)


@require_GET
@account_role_required("student")
def my_teacher_surveys_view(request):
    try:
        student = current_student(
            request.user,
            request.GET.get("student_code"),
        )

        surveys = (
            TeacherSurvey.objects
            .filter(enrollment__student=student)
            .select_related("enrollment__offering__lesson")
            .order_by("-submitted_at")[:200]
        )

        return JsonResponse({
            "count": len(surveys),
            "results": [_survey_payload(item) for item in surveys],
        })

    except APIError as error:
        return _handle_error(error)

# Staff review queue for grade appeals. Decisions continue through the shared
# requests transition API at /api/requests/grade-appeal/<id>/review/.
from django.db.models import Avg, Count
from apps.core.accounts.permissions import account_role_required, role_required
from apps.core.accounts.services import current_user_account, _normalize_role
from apps.core.models import Teacher


@require_GET
@account_role_required("professor", "education_officer", "admin")
def grade_appeal_review_queue_view(request):
    account = current_user_account(request)
    role_name = _normalize_role(account.role.role_name) if account else ""
    is_admin = request.user.is_superuser or role_name == "admin"
    appeals = GradeAppeal.objects.select_related(
        "appeal_status", "enrollment__student__person", "enrollment__offering__lesson", "enrollment__offering__teacher__person"
    ).order_by("appeal_date", "pk")
    if not is_admin and role_name == "professor":
        appeals = appeals.filter(enrollment__offering__teacher__person=request.user)
    elif not is_admin and role_name != "education_officer":
        return error_response("permission_denied", "This role cannot review grade appeals.", 403)
    appeals = appeals.filter(appeal_status__code__in=["submitted", "pending", "in_review"])
    results = [{
        "id": appeal.pk,
        "enrollment_id": appeal.enrollment_id,
        "student_code": appeal.enrollment.student.student_code,
        "student_name": appeal.enrollment.student.person.full_name,
        "course": appeal.enrollment.offering.lesson.title,
        "teacher": appeal.enrollment.offering.teacher.person.full_name,
        "reason": appeal.appeal_reason,
        "appeal_date": appeal.appeal_date.isoformat(),
        "status": ({"code": appeal.appeal_status.code, "label": appeal.appeal_status.label} if appeal.appeal_status_id else None),
        "can_approve": role_name in {"education_officer", "admin"} or request.user.is_superuser,
    } for appeal in appeals[:500]]
    return JsonResponse({"count": len(results), "appeals": results, "decision_endpoint": "/api/requests/grade-appeal/<request_id>/review/"})


@require_GET
@role_required("professor", "admin")
def teacher_survey_summary_view(request):
    is_admin = request.user.is_superuser or "admin" in role_codes_for(request.user)
    surveys = TeacherSurvey.objects.select_related("enrollment__offering__lesson", "enrollment__offering__term", "enrollment__offering__teacher")
    if not is_admin:
        if not Teacher.objects.filter(person=request.user).exists():
            return error_response("teacher_profile_not_found", "Teacher profile not found.", 404)
        surveys = surveys.filter(enrollment__offering__teacher__person=request.user)
    offering_id = request.GET.get("offering_id", "").strip()
    if offering_id:
        if not offering_id.isdigit() or int(offering_id) <= 0:
            return error_response("invalid_offering_id", "offering_id must be a positive integer.", 400)
        surveys = surveys.filter(enrollment__offering_id=int(offering_id))
    groups = surveys.values(
        "enrollment__offering_id", "enrollment__offering__lesson__title", "enrollment__offering__term__term_code"
    ).annotate(
        response_count=Count("pk"),
        average_overall=Avg("overall_rating"),
        average_teaching_quality=Avg("teaching_quality"),
        average_behavior=Avg("behavior"),
    ).order_by("enrollment__offering__term__term_code", "enrollment__offering__lesson__title")
    results = []
    for group in groups:
        enough_responses = group["response_count"] >= 5
        results.append({
            "offering_id": group["enrollment__offering_id"],
            "course": group["enrollment__offering__lesson__title"],
            "term": group["enrollment__offering__term__term_code"],
            "response_count": group["response_count"] if enough_responses else None,
            "suppressed": not enough_responses,
            "average_overall": round(group["average_overall"], 2) if enough_responses and group["average_overall"] is not None else None,
            "average_teaching_quality": round(group["average_teaching_quality"], 2) if enough_responses and group["average_teaching_quality"] is not None else None,
            "average_behavior": round(group["average_behavior"], 2) if enough_responses and group["average_behavior"] is not None else None,
        })
    return JsonResponse({"count": len(results), "minimum_responses": 5, "results": results})

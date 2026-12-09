"""Read-only student and supervisor APIs for academic record tables."""
from django.http import JsonResponse
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_GET

from apps.core.accounts.permissions import account_role_required
from apps.core.accounts.services import current_academic_management_scope, current_account_role, current_student, current_user_account
from apps.core.api import APIError, error_response
from apps.core.models import Constant, Curriculum, EducationalChangeLog, GraduationAudit, Student, Teacher, ThesisProgressReport


def _student_or_error(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _visible_students(request):
    """Return the student queryset visible to the exact active account."""
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)

    role = current_account_role(request)
    if role in {"admin", "education_officer"}:
        return Student.objects.all(), None

    if role in {"faculty_manager", "department_manager"}:
        scope = current_academic_management_scope(request)
        if scope is None:
            return None, error_response("academic_scope_required", "A valid academic management scope is required.", 403)
        if role == "faculty_manager":
            return Student.objects.filter(field__department__faculty_id=scope.faculty_id), None
        return Student.objects.filter(field__department_id=scope.department_id), None

    try:
        student = current_student(request.user)
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)
    return Student.objects.filter(pk=student.pk), None


def _teacher_for_user(user):
    return Teacher.objects.filter(person=user).first()


def _record_id(value, field):
    if isinstance(value, bool):
        raise APIError("invalid_field", f"{field} must be a positive integer.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise APIError("invalid_field", f"{field} must be a positive integer.")
    if parsed <= 0 or str(parsed) != str(value).strip():
        raise APIError("invalid_field", f"{field} must be a positive integer.")
    return parsed


def _constant(value):
    return {"id": value.pk, "code": value.code, "label": value.label} if value else None


@require_GET
def graduation_audits_view(request):
    students, error = _visible_students(request)
    if error:
        return error
    rows = GraduationAudit.objects.filter(student__in=students).select_related("student", "curriculum", "curriculum__field", "graduation_status")
    return JsonResponse({"graduation_audits": [{
        "id": row.pk, "curriculum_id": row.curriculum_id,
        "curriculum_field": row.curriculum.field.field_name,
        "status": _constant(row.graduation_status), "audit_date": row.audit_date.isoformat(),
        "remaining_units": row.remaining_units,
        "is_graduation_eligible": row.is_graduation_eligible,
    } for row in rows]})


@require_GET
def educational_change_logs_view(request):
    students, error = _visible_students(request)
    if error:
        return error
    rows = EducationalChangeLog.objects.filter(student__in=students).select_related("student", "change_type", "changed_by__person")
    return JsonResponse({"change_logs": [{
        "id": row.pk, "change_type": _constant(row.change_type),
        "changed_by": row.changed_by.person.full_name,
        "changed_at": row.changed_at.isoformat(), "description": row.description,
    } for row in rows]})


def _report_payload(row):
    return {
        "id": row.pk, "student_id": row.student_id,
        "student_code": row.student.student_code,
        "teacher_id": row.teacher_id,
        "teacher_name": row.teacher.person.full_name,
        "content": row.report_content,
        "review_status": _constant(row.review_status),
    }


@require_GET
def thesis_progress_reports_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    role = current_account_role(request)
    teacher = _teacher_for_user(request.user)
    if role in {"admin", "education_officer"}:
        rows = ThesisProgressReport.objects.all()
    elif role in {"faculty_manager", "department_manager"}:
        students, error = _visible_students(request)
        if error:
            return error
        rows = ThesisProgressReport.objects.filter(student__in=students)
    else:
        # A person may legitimately hold both student and teacher records.
        # Return only the union of their own reports and reports assigned to them.
        try:
            student = current_student(request.user)
        except APIError:
            student = None
        if teacher is None and student is None:
            return error_response("academic_profile_required", "An associated student or teacher profile is required.", 403)
        visibility = Q()
        if teacher is not None:
            visibility |= Q(teacher=teacher)
        if student is not None:
            visibility |= Q(student=student)
        rows = ThesisProgressReport.objects.filter(visibility)
    rows = rows.select_related("student", "teacher__person", "review_status")
    return JsonResponse({"reports": [_report_payload(row) for row in rows.order_by("-report_id")]})


@require_GET
def thesis_progress_report_detail_view(request, report_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    row = ThesisProgressReport.objects.select_related("student", "teacher__person", "review_status").filter(pk=report_id).first()
    if row is None:
        return error_response("report_not_found", "Thesis progress report not found.", 404)
    role = current_account_role(request)
    if role in {"admin", "education_officer"}:
        return JsonResponse({"report": _report_payload(row)})
    if role in {"faculty_manager", "department_manager"}:
        students, error = _visible_students(request)
        if error:
            return error
        if students.filter(pk=row.student_id).exists():
            return JsonResponse({"report": _report_payload(row)})
        return error_response("report_not_found", "Thesis progress report not found.", 404)
    teacher = _teacher_for_user(request.user)
    if teacher and row.teacher_id == teacher.pk:
        return JsonResponse({"report": _report_payload(row)})
    try:
        student = current_student(request.user)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    if row.student_id != student.pk:
        return error_response("report_not_found", "Thesis progress report not found.", 404)
    return JsonResponse({"report": _report_payload(row)})


@require_POST
@account_role_required("admin")
def graduation_audit_create_view(request):
    from apps.core.api import read_json
    from django.db import IntegrityError
    try:
        data = read_json(request)
        if set(data) != {"student_id", "curriculum_id"}:
            raise APIError("invalid_fields", "Only student_id and curriculum_id are accepted.")
        student = get_object_or_404(Student, pk=_record_id(data.get("student_id"), "student_id"))
        curriculum = get_object_or_404(Curriculum, pk=_record_id(data.get("curriculum_id"), "curriculum_id"), is_active=True, field=student.field)
        status = Constant.objects.filter(category="graduation_status", code="under_review", is_active=True).first()
        if status is None:
            raise APIError("graduation_status_unavailable", "The initial graduation status is not configured.", 503)
        row = GraduationAudit.objects.create(student=student, curriculum=curriculum, graduation_status=status)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    except IntegrityError:
        return error_response("graduation_audit_exists", "An audit already exists for this student and curriculum.", 409)
    return JsonResponse({"id": row.pk, "student_id": row.student_id, "curriculum_id": row.curriculum_id, "status": _constant(row.graduation_status)}, status=201)


@require_POST
def graduation_audit_status_view(request, audit_id):
    """Change a graduation audit status within the active account's academic scope."""
    from apps.core.api import read_json

    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    role = current_account_role(request)
    if role not in {"admin", "education_officer", "faculty_manager", "department_manager"}:
        return error_response("permission_denied", "The active account cannot review graduation audits.", 403)

    students, scope_error = _visible_students(request)
    if scope_error:
        return scope_error

    try:
        data = read_json(request)
        if set(data) != {"status_code"}:
            raise APIError("invalid_fields", "Only the status_code field is accepted.")
        status_code = data.get("status_code")
        if not isinstance(status_code, str) or not status_code.strip():
            raise APIError("invalid_status", "status_code must be a non-empty string.")
        status_code = status_code.strip()
        account = current_user_account(request)
        if account is None:
            raise APIError("active_account_required", "An active account is required.", 403)
        with transaction.atomic():
            row = GraduationAudit.objects.select_for_update().filter(pk=audit_id, student__in=students).first()
            if row is None:
                return error_response("graduation_audit_not_found", "Graduation audit not found.", 404)
            new_status = Constant.objects.filter(category="graduation_status", code=status_code, is_active=True).first()
            if new_status is None:
                raise APIError("invalid_status", "The requested active graduation status is not configured.")
            if row.graduation_status_id == new_status.pk:
                raise APIError("unchanged_status", "The graduation audit already has this status.", 409)
            # The model's eligibility flag already requires zero remaining units.
            # Reject a contradictory persisted status instead of merely hiding it
            # behind is_graduation_eligible=False in the response.
            if new_status.code == "eligible" and row.remaining_units > 0:
                raise APIError(
                    "graduation_requirements_incomplete",
                    "The student cannot be marked eligible while required curriculum units remain.",
                    409,
                )
            change_type = Constant.objects.filter(category="change_type", code="status_change", is_active=True).first()
            if change_type is None:
                raise APIError("change_type_unavailable", "The educational status-change type is not configured.", 503)
            previous = row.graduation_status.label if row.graduation_status else "نامشخص"
            row.graduation_status = new_status
            row.save(update_fields=["graduation_status"])
            EducationalChangeLog.objects.create(
                student=row.student,
                change_type=change_type,
                changed_by=account,
                description=f"تغییر وضعیت بررسی فارغ‌التحصیلی از «{previous}» به «{new_status.label}» (شناسه بررسی: {row.pk})",
            )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)

    return JsonResponse({
        "graduation_audit": {
            "id": row.pk,
            "student_id": row.student_id,
            "status": _constant(row.graduation_status),
            "remaining_units": row.remaining_units,
            "is_graduation_eligible": row.is_graduation_eligible,
        }
    })


@require_POST
@account_role_required("admin")
def educational_change_log_create_view(request):
    from apps.core.api import read_json
    try:
        data = read_json(request)
        if set(data) - {"student_id", "change_type_id", "description"} or not {"student_id", "change_type_id"}.issubset(data):
            raise APIError("invalid_fields", "student_id and change_type_id are required; only description is optional.")
        student = get_object_or_404(Student, pk=_record_id(data.get("student_id"), "student_id"))
        change_type = get_object_or_404(Constant, pk=_record_id(data.get("change_type_id"), "change_type_id"), category="change_type", is_active=True)
        description = data.get("description", "")
        if not isinstance(description, str) or len(description) > 10000:
            raise APIError("invalid_description", "description must be a string of at most 10000 characters.")
        account = current_user_account(request)
        if account is None:
            raise APIError("active_account_required", "An active administrator account is required.", 403)
        row = EducationalChangeLog.objects.create(student=student, change_type=change_type, changed_by=account, description=description.strip())
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"change_log": {"id": row.pk, "student_id": row.student_id, "change_type": _constant(row.change_type), "changed_by": row.changed_by_id, "changed_at": row.changed_at.isoformat(), "description": row.description}}, status=201)


@require_POST
@account_role_required("admin")
def thesis_progress_report_create_view(request):
    from apps.core.api import read_json
    try:
        data = read_json(request)
        if set(data) != {"student_id", "teacher_id", "content"}:
            raise APIError("invalid_fields", "Only student_id, teacher_id, and content are accepted.")
        student = get_object_or_404(Student, pk=_record_id(data.get("student_id"), "student_id"))
        teacher = get_object_or_404(Teacher, pk=_record_id(data.get("teacher_id"), "teacher_id"))
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    content = data.get("content")
    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 20000:
        return error_response("invalid_content", "content is required and must be at most 20000 characters.", 400)
    status = Constant.objects.filter(category="thesis_review_status", code="pending", is_active=True).first()
    if status is None:
        return error_response("thesis_status_unavailable", "The initial thesis review status is not configured.", 503)
    row = ThesisProgressReport.objects.create(student=student, teacher=teacher, report_content=content.strip(), review_status=status)
    return JsonResponse({"report": _report_payload(row)}, status=201)


@require_POST
def thesis_progress_report_review_view(request, report_id):
    """Allow the assigned teacher account to review and audit a progress report."""
    from apps.core.api import read_json
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)

    teacher = _teacher_for_user(request.user)
    account = current_user_account(request)
    if teacher is None or account is None or current_account_role(request) != "professor":
        return error_response("permission_denied", "An active professor account is required to review thesis progress reports.", 403)

    try:
        data = read_json(request)
        if set(data) != {"status"}:
            raise APIError("invalid_fields", "Only the status field is accepted.")
        code = data.get("status")
        allowed = {"in_review", "approved", "rejected", "needs_revision"}
        if not isinstance(code, str) or code not in allowed:
            raise APIError("invalid_review_status", "status must be in_review, approved, rejected, or needs_revision.")

        with transaction.atomic():
            row = (
                ThesisProgressReport.objects.select_for_update()
                .select_related("student", "teacher__person", "review_status")
                .filter(pk=report_id, teacher=teacher)
                .first()
            )
            if row is None:
                return error_response("report_not_found", "Thesis progress report not found.", 404)
            status = Constant.objects.filter(category="thesis_review_status", code=code, is_active=True).first()
            if status is None:
                raise APIError("thesis_status_unavailable", "The requested thesis review status is not configured.", 503)
            if row.review_status_id == status.pk:
                raise APIError("unchanged_status", "The report already has this review status.", 409)
            change_type = Constant.objects.filter(category="change_type", code="status_change", is_active=True).first()
            if change_type is None:
                raise APIError("change_type_unavailable", "The educational status-change type is not configured.", 503)
            previous = row.review_status.label if row.review_status else "نامشخص"
            row.review_status = status
            row.save(update_fields=["review_status"])
            EducationalChangeLog.objects.create(
                student=row.student,
                change_type=change_type,
                changed_by=account,
                description=(
                    f"تغییر وضعیت گزارش پیشرفت پایان‌نامه شماره {row.pk} از «{previous}» "
                    f"به «{status.label}» توسط {account.person.full_name}."
                ),
            )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"report": _report_payload(row)})

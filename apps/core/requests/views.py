"""Role-aware JSON review endpoint for existing request models."""

from decimal import Decimal, InvalidOperation

from django.http import JsonResponse
from django.db import transaction
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from apps.core.api import APIError, error_response, read_json
from apps.core.requests.services import REQUEST_MODELS, transition_request
from apps.core.accounts.services import (
    current_student,
    current_user_account,
    current_account_role,
    current_academic_management_scope,
    _normalize_role,
    USER_ACCOUNT_SESSION_KEY,
)
from apps.core.models import (
    CreditTransferRequest,
    GradeAppeal,
    Constant,
    RefundRequest,
    TransferRequest,
    Student,
    UserAccount,
    EducationalChangeLog,
)
def _reviewer_account_for_request(request):
    account = current_user_account(request)
    if account is not None:
        return account

    # Backward compatibility for authenticated users with exactly
    # one active account and no account selected in the session.
    if request.session.get(USER_ACCOUNT_SESSION_KEY) is not None:
        return None

    accounts = list(
        UserAccount.objects
        .select_related("role", "person")
        .filter(
            person=request.user,
            is_active=True,
            role__is_active=True,
        )
        .order_by("pk")[:2]
    )

    return accounts[0] if len(accounts) == 1 else None


@require_POST
def review_view(request, request_type, request_id):
    definition = REQUEST_MODELS.get(request_type)
    if definition is None:
        return error_response("request_type_not_found", "Request type not found.", 404)
    if not request.user.is_authenticated:
        return error_response(
            "authentication_required", "Authentication is required.", 401
        )

    try:
        payload = read_json(request)
        if set(payload) - {"target_status", "review_note", "final_score"}:
            raise APIError("invalid_fields", "Only target_status, review_note, and final_score are accepted.")
        target_status = payload.get("target_status")
        if not isinstance(target_status, str) or not target_status.strip():
            raise APIError("missing_target_status", "A target_status is required.")
        review_note = payload.get("review_note", "")
        if not isinstance(review_note, str) or len(review_note) > 3000:
            raise APIError("invalid_review_note", "review_note must be a string of at most 3000 characters.")
        final_score = payload.get("final_score")
        if request_type == "grade-appeal":
            if target_status.strip().casefold() == "approved" and "final_score" not in payload:
                raise APIError("final_score_required", "An approved grade appeal requires the final approved score.")
            if target_status.strip().casefold() != "approved" and "final_score" in payload:
                raise APIError("final_score_not_allowed", "A final score can only be supplied when approving a grade appeal.")
        elif "final_score" in payload:
            raise APIError("final_score_not_supported", "final_score is only supported for grade appeals.")
        if final_score is not None:
            if isinstance(final_score, bool):
                raise APIError("invalid_final_score", "final_score must be a number between 0 and 20.")
            try:
                final_score = Decimal(str(final_score))
            except (InvalidOperation, TypeError, ValueError):
                raise APIError("invalid_final_score", "final_score must be a valid number between 0 and 20.")
            if not final_score.is_finite() or final_score < 0 or final_score > 20:
                raise APIError("invalid_final_score", "final_score must be between 0 and 20.")
        instance = definition.model.objects.filter(pk=request_id).first()
        if instance is None:
            raise APIError("request_not_found", "Request not found.", 404)
        reviewer_account = _reviewer_account_for_request(request)

        if reviewer_account is None:
            raise APIError(
                "permission_denied",
                "An active reviewer account is required.",
                403,
            )

        reviewer_role = current_account_role(request) or _normalize_role(reviewer_account.role.role_name)
        if reviewer_role in {"faculty_manager", "department_manager"}:
            scope = current_academic_management_scope(request)
            if scope is None:
                raise APIError("permission_denied", "A valid academic management scope is required.", 403)
            student = instance.student
            if reviewer_role == "faculty_manager":
                in_scope = student.field.department.faculty_id == scope.faculty_id
            else:
                in_scope = student.field.department_id == scope.department_id
            if not in_scope:
                raise APIError("permission_denied", "The request is outside your academic management scope.", 403)

        if review_note.strip() and not isinstance(instance, RefundRequest):
            raise APIError("review_note_not_supported", "This request type does not support review notes.")

        with transaction.atomic():
            previous_status = getattr(instance, definition.status_field)
            updated = transition_request(
                instance,
                target_status,
                reviewer=reviewer_account,
                review_note=review_note,
                final_score=final_score,
            )
            if isinstance(instance, (TransferRequest, CreditTransferRequest)) and previous_status is not None and previous_status.code != target_status.strip().casefold():
                change_type = Constant.objects.filter(
                    category="change_type", code="status_change", is_active=True
                ).first()
                if change_type is None:
                    raise APIError("change_type_unavailable", "The educational status-change type is not configured.", 503)
                new_status = getattr(updated, definition.status_field)
                EducationalChangeLog.objects.create(
                    student=updated.student,
                    change_type=change_type,
                    changed_by=reviewer_account,
                    description=(
                        f"تغییر وضعیت درخواست {'مهمانی' if isinstance(updated, TransferRequest) else 'تطبیق واحد'} "
                        f"شماره {updated.pk} از «{previous_status.label}» به «{new_status.label}» "
                        f"توسط {reviewer_account.person.full_name}."
                    ),
                )
            if isinstance(instance, GradeAppeal) and previous_status is not None and previous_status.code != target_status.strip().casefold():
                change_type = Constant.objects.filter(
                    category="change_type", code="status_change", is_active=True
                ).first()
                if change_type is None:
                    raise APIError("change_type_unavailable", "The educational status-change type is not configured.", 503)
                new_status = updated.appeal_status
                grade_detail = f" نمره نهایی: {final_score}." if target_status.strip().casefold() == "approved" else ""
                EducationalChangeLog.objects.create(
                    student=updated.enrollment.student,
                    change_type=change_type,
                    changed_by=reviewer_account,
                    description=(
                        f"بررسی اعتراض به نمره شماره {updated.pk} برای درس «{updated.enrollment.offering.lesson.title}»: "
                        f"تغییر وضعیت از «{previous_status.label}» به «{new_status.label}» توسط "
                        f"{reviewer_account.person.full_name}.{grade_detail}"
                    ),
                )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    status = getattr(updated, definition.status_field)
    return JsonResponse(
        {
            "request": {
                "id": updated.pk,
                "type": request_type,
                "status": status.code if status else None,
                "reviewed_at": updated.reviewed_at.isoformat() if isinstance(updated, RefundRequest) and updated.reviewed_at else None,
                "reviewed_by": updated.reviewed_by_id if isinstance(updated, RefundRequest) else None,
            }
        }
    )


def _student_request_auth(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as error:
        return None, error_response(error.code, error.message, error.status_code)


def _request_status_payload(status):
    if status is None:
        return None
    return {"code": status.code, "label": status.label}


def _transfer_payload(item):
    return {
        "id": item.pk,
        "destination_university": item.destination_university,
        "status": _request_status_payload(item.review_status),
        "course_compatibility_result": item.course_compatibility_result,
        "created_at": item.created_at.isoformat(),
    }


def _credit_transfer_payload(item):
    return {
        "id": item.pk,
        "source_university": item.source_university,
        "status": _request_status_payload(item.status),
        "request_date": item.request_date.isoformat(),
    }


def _initial_review_status():
    status = Constant.objects.filter(
        category="review_status", code="pending", is_active=True
    ).first()
    if status is None:
        raise APIError(
            "request_status_unavailable",
            "The initial request status has not been configured.",
            500,
        )
    return status


@require_http_methods(["GET", "POST"])
def transfer_requests_view(request):
    """List or create transfer requests owned by the authenticated student."""
    student, denied = _student_request_auth(request)
    if denied:
        return denied
    if request.method == "GET":
        items = TransferRequest.objects.filter(student=student).select_related("review_status")
        return JsonResponse({"requests": [_transfer_payload(item) for item in items]})
    try:
        payload = read_json(request)
        if set(payload) != {"destination_university"}:
            raise APIError("invalid_fields", "Only destination_university is accepted.")
        destination = payload.get("destination_university")
        if not isinstance(destination, str) or not destination.strip() or len(destination.strip()) > 255:
            raise APIError("invalid_destination_university", "destination_university is required and must be at most 255 characters.")
        item = TransferRequest.objects.create(
            student=student,
            destination_university=destination.strip(),
            review_status=_initial_review_status(),
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    return JsonResponse({"request": _transfer_payload(item)}, status=201)


@require_GET
def transfer_request_detail_view(request, request_id):
    student, denied = _student_request_auth(request)
    if denied:
        return denied
    item = TransferRequest.objects.filter(
        pk=request_id, student=student
    ).select_related("review_status").first()
    if item is None:
        return error_response("request_not_found", "Request not found.", 404)
    return JsonResponse({"request": _transfer_payload(item)})


@require_http_methods(["GET", "POST"])
def credit_transfer_requests_view(request):
    """List or create credit-transfer requests owned by the current student."""
    student, denied = _student_request_auth(request)
    if denied:
        return denied
    if request.method == "GET":
        items = CreditTransferRequest.objects.filter(student=student).select_related("status")
        return JsonResponse({"requests": [_credit_transfer_payload(item) for item in items]})
    try:
        payload = read_json(request)
        if set(payload) != {"source_university"}:
            raise APIError("invalid_fields", "Only source_university is accepted.")
        source = payload.get("source_university")
        if not isinstance(source, str) or not source.strip() or len(source.strip()) > 255:
            raise APIError("invalid_source_university", "source_university is required and must be at most 255 characters.")
        item = CreditTransferRequest.objects.create(
            student=student,
            source_university=source.strip(),
            status=_initial_review_status(),
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    return JsonResponse({"request": _credit_transfer_payload(item)}, status=201)


@require_GET
def credit_transfer_request_detail_view(request, request_id):
    student, denied = _student_request_auth(request)
    if denied:
        return denied
    item = CreditTransferRequest.objects.filter(
        pk=request_id, student=student
    ).select_related("status").first()
    if item is None:
        return error_response("request_not_found", "Request not found.", 404)
    return JsonResponse({"request": _credit_transfer_payload(item)})


def _management_student_queryset(request, allowed_roles):
    """Return a role-checked student queryset for management review queues."""
    if not request.user.is_authenticated:
        raise APIError("authentication_required", "Authentication is required.", 401)
    account = _reviewer_account_for_request(request)
    if account is None:
        raise APIError("permission_denied", "An active reviewer account is required.", 403)
    role = current_account_role(request) or _normalize_role(account.role.role_name)
    if role not in allowed_roles:
        raise APIError("permission_denied", "The active account cannot access this review queue.", 403)
    students = Student.objects.all()
    if role in {"faculty_manager", "department_manager"}:
        scope = current_academic_management_scope(request)
        if scope is None:
            raise APIError("permission_denied", "A valid academic management scope is required.", 403)
        if role == "faculty_manager":
            students = students.filter(field__department__faculty_id=scope.faculty_id)
        else:
            students = students.filter(field__department_id=scope.department_id)
    return students


@require_GET
def transfer_management_queue_view(request):
    try:
        students = _management_student_queryset(
            request, {"admin", "education_officer", "faculty_manager", "department_manager"}
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    items = (TransferRequest.objects.filter(student__in=students)
             .select_related("review_status", "student", "student__person", "student__field")
             .order_by("-created_at"))
    return JsonResponse({"requests": [
        {**_transfer_payload(item), "student_name": item.student.person.full_name,
         "student_code": item.student.student_code,
         "field": item.student.field.field_name}
        for item in items
    ]})


@require_GET
def credit_transfer_management_queue_view(request):
    try:
        students = _management_student_queryset(
            request, {"admin", "education_officer", "faculty_manager", "department_manager"}
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    items = (CreditTransferRequest.objects.filter(student__in=students)
             .select_related("status", "student", "student__person", "student__field")
             .order_by("-request_date"))
    return JsonResponse({"requests": [
        {**_credit_transfer_payload(item), "student_name": item.student.person.full_name,
         "student_code": item.student.student_code,
         "field": item.student.field.field_name}
        for item in items
    ]})

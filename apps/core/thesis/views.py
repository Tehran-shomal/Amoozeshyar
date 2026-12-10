from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST
from apps.core.accounts.services import (
    current_student, current_account_role, current_academic_management_scope,
    current_user_account,
)
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Constant, EducationalChangeLog, Proposal, Student


def _student(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _serialize(item):
    status = item.proposal_status
    return {"id": item.pk, "title": item.proposal_title, "description": item.proposal_description,
            "status": ({"code": status.code, "label": status.label} if status else None),
            "submitted_at": item.proposal_submitted_at.isoformat()}


@require_GET
def proposals_view(request):
    student, error = _student(request)
    if error:
        return error
    items = Proposal.objects.filter(proposal_student_link=student).select_related("proposal_status")
    return JsonResponse({"proposals": [_serialize(item) for item in items]})


@require_POST
def create_proposal_view(request):
    student, error = _student(request)
    if error:
        return error
    try:
        payload = read_json(request)
        if set(payload) != {"title", "description"}:
            raise APIError("invalid_fields", "Only title and description are accepted.")
        title, description = payload.get("title"), payload.get("description")
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 255:
            raise APIError("invalid_title", "title is required and must be at most 255 characters.")
        if not isinstance(description, str) or not description.strip() or len(description.strip()) > 20000:
            raise APIError("invalid_description", "description is required and must be at most 20000 characters.")
        status = Constant.objects.filter(category="proposal_status", code="submitted", is_active=True).first()
        if status is None:
            status = Constant.objects.filter(category="proposal_status", code="pending", is_active=True).first()
        if status is None:
            raise APIError("proposal_status_unavailable", "The initial proposal status is not configured.", 503)
        item = Proposal.objects.create(proposal_student_link=student, proposal_title=title.strip(),
            proposal_description=description.strip(), proposal_status=status)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"proposal": _serialize(item)}, status=201)


@require_GET
def proposal_detail_view(request, proposal_id):
    student, error = _student(request)
    if error:
        return error
    item = get_object_or_404(Proposal.objects.select_related("proposal_status"),
        pk=proposal_id, proposal_student_link=student)
    return JsonResponse({"proposal": _serialize(item)})


@require_POST
def review_proposal_view(request, proposal_id):
    """Review a student's proposal within the active academic management scope."""
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)

    role = current_account_role(request)
    if role not in {"admin", "education_officer", "faculty_manager", "department_manager"}:
        return error_response("permission_denied", "The active account cannot review proposals.", 403)

    if role in {"faculty_manager", "department_manager"}:
        scope = current_academic_management_scope(request)
        if scope is None:
            return error_response("academic_scope_required", "A valid academic management scope is required.", 403)
        visible_students = Student.objects.all()
        if role == "faculty_manager":
            visible_students = visible_students.filter(field__department__faculty_id=scope.faculty_id)
        else:
            visible_students = visible_students.filter(field__department_id=scope.department_id)
    else:
        visible_students = Student.objects.all()

    reviewer = current_user_account(request)
    if reviewer is None:
        return error_response("active_account_required", "An active reviewer account is required.", 403)

    try:
        payload = read_json(request)
        unknown = set(payload) - {"status_code", "review_note"}
        if unknown:
            raise APIError("unknown_fields", f"Unknown fields: {', '.join(sorted(unknown))}.")
        status_code = payload.get("status_code")
        if not isinstance(status_code, str) or not status_code.strip():
            raise APIError("invalid_status", "status_code must be a non-empty string.")
        status_code = status_code.strip()
        review_note = payload.get("review_note", "")
        if not isinstance(review_note, str) or len(review_note) > 3000:
            raise APIError("invalid_review_note", "review_note must be a string of at most 3000 characters.")

        with transaction.atomic():
            proposal = (
                Proposal.objects.select_for_update()
                .select_related("proposal_student_link", "proposal_status")
                .filter(pk=proposal_id, proposal_student_link__in=visible_students)
                .first()
            )
            if proposal is None:
                return error_response("proposal_not_found", "Proposal not found.", 404)

            new_status = Constant.objects.filter(
                category="proposal_status", code=status_code, is_active=True
            ).first()
            if new_status is None:
                raise APIError("invalid_status", "The requested active proposal status is not configured.")
            if proposal.proposal_status_id == new_status.pk:
                raise APIError("unchanged_status", "The proposal already has this status.", 409)

            change_type = Constant.objects.filter(
                category="change_type", code="status_change", is_active=True
            ).first()
            if change_type is None:
                raise APIError("change_type_unavailable", "The educational status-change type is not configured.", 503)

            previous_label = proposal.proposal_status.label if proposal.proposal_status else "نامشخص"
            proposal.proposal_status = new_status
            proposal.save(update_fields=["proposal_status"])
            description = (
                f"تغییر وضعیت پروپوزال شماره {proposal.pk} از «{previous_label}» "
                f"به «{new_status.label}» توسط {reviewer.person.full_name}."
            )
            if review_note.strip():
                description += f" توضیح بررسی: {review_note.strip()}"
            EducationalChangeLog.objects.create(
                student=proposal.proposal_student_link,
                change_type=change_type,
                changed_by=reviewer,
                description=description,
            )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)

    return JsonResponse({"proposal": _serialize(proposal)})


@require_GET
def proposal_management_queue_view(request):
    """Role-scoped proposal queue; student-owned list remains unchanged."""
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    role = current_account_role(request)
    if role not in {"admin", "education_officer", "faculty_manager", "department_manager"}:
        return error_response("permission_denied", "The active account cannot access the proposal review queue.", 403)
    items = Proposal.objects.select_related(
        "proposal_status", "proposal_student_link", "proposal_student_link__person",
        "proposal_student_link__field", "proposal_student_link__field__department",
    )
    if role in {"faculty_manager", "department_manager"}:
        scope = current_academic_management_scope(request)
        if scope is None:
            return error_response("academic_scope_required", "A valid academic management scope is required.", 403)
        if role == "faculty_manager":
            items = items.filter(proposal_student_link__field__department__faculty_id=scope.faculty_id)
        else:
            items = items.filter(proposal_student_link__field__department_id=scope.department_id)
    return JsonResponse({"proposals": [
        {**_serialize(item), "student_name": item.proposal_student_link.person.full_name,
         "student_code": item.proposal_student_link.student_code,
         "field": item.proposal_student_link.field.field_name}
        for item in items.order_by("-proposal_submitted_at")
    ]})

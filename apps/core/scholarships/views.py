from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST
from apps.core.accounts.services import current_student
from apps.core.accounts.permissions import account_role_required
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Constant, ScholarshipApplication


def _student(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _serialize(item):
    status = item.scholarship_status
    return {"id": item.pk, "scholarship_type": item.scholarship_type,
            "reason": item.scholarship_reason,
            "status": ({"code": status.code, "label": status.label} if status else None),
            "submitted_at": item.scholarship_submitted_at.isoformat()}


@require_GET
def scholarship_applications_view(request):
    student, error = _student(request)
    if error:
        return error
    items = ScholarshipApplication.objects.filter(scholarship_applicant=student).select_related("scholarship_status")
    return JsonResponse({"applications": [_serialize(item) for item in items]})


@require_GET
@account_role_required("scholarship_officer", "admin")
def scholarship_management_queue_view(request):
    """Role-protected queue for scholarship application reviewers."""
    items = ScholarshipApplication.objects.select_related(
        "scholarship_applicant__person", "scholarship_status"
    ).order_by("-scholarship_submitted_at", "-pk")
    return JsonResponse({
        "count": items.count(),
        "applications": [
            {
                **_serialize(item),
                "student_code": item.scholarship_applicant.student_code,
                "student_name": item.scholarship_applicant.person.full_name,
            }
            for item in items[:500]
        ],
    })


@require_POST
def create_scholarship_application_view(request):
    student, error = _student(request)
    if error:
        return error
    try:
        payload = read_json(request)
        if set(payload) != {"scholarship_type", "reason"}:
            raise APIError("invalid_fields", "Only scholarship_type and reason are accepted.")
        kind, reason = payload.get("scholarship_type"), payload.get("reason")
        if not isinstance(kind, str) or not kind.strip() or len(kind.strip()) > 50:
            raise APIError("invalid_scholarship_type", "scholarship_type is required and must be at most 50 characters.")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 10000:
            raise APIError("invalid_reason", "reason is required and must be at most 10000 characters.")
        pending = Constant.objects.filter(category="review_status", code="pending", is_active=True).first()
        if pending is None:
            pending = Constant.objects.filter(category="review_status", code="submitted", is_active=True).first()
        if pending is None:
            raise APIError("review_status_unavailable", "The pending review status is not configured.", 503)
        item = ScholarshipApplication.objects.create(scholarship_applicant=student,
            scholarship_type=kind.strip(), scholarship_reason=reason.strip(), scholarship_status=pending)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"application": _serialize(item)}, status=201)


@require_GET
def scholarship_application_detail_view(request, application_id):
    student, error = _student(request)
    if error:
        return error
    item = get_object_or_404(ScholarshipApplication.objects.select_related("scholarship_status"),
        pk=application_id, scholarship_applicant=student)
    return JsonResponse({"application": _serialize(item)})

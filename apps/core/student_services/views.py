"""Student-owned service request API."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from apps.core.api import APIError, error_response, read_json
from apps.core.accounts.services import current_student
from apps.core.models import Constant, StudentServiceRequest


def _auth(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    return None


def _student(request):
    try:
        return current_student(request.user)
    except APIError as exc:
        raise exc


def _initial_review_status():
    status = Constant.objects.filter(
        category="review_status", code="submitted", is_active=True
    ).first()
    if status is None:
        raise APIError(
            "request_status_unavailable",
            "The initial student-service request status has not been configured.",
            500,
        )
    return status


def _payload(item):
    return {
        "id": item.pk,
        "student_code": item.service_requester.student_code,
        "type": ({"code": item.service_request_kind.code, "label": item.service_request_kind.label} if item.service_request_kind_id else None),
        "data": item.service_request_data,
        "status": ({"code": item.service_decision_state.code, "label": item.service_decision_state.label} if item.service_decision_state_id else None),
    }


@require_GET
def service_types_view(request):
    denied = _auth(request)
    if denied:
        return denied
    items = Constant.objects.filter(category="service_request_type", is_active=True).order_by("label")
    return JsonResponse({"service_types": [{"code": x.code, "label": x.label} for x in items]})


@require_GET
def service_requests_view(request):
    denied = _auth(request)
    if denied:
        return denied
    try:
        student = _student(request)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    qs = StudentServiceRequest.objects.filter(service_requester=student).select_related("service_request_kind", "service_decision_state")
    return JsonResponse({"requests": [_payload(x) for x in qs]})


@require_POST
def create_service_request_view(request):
    denied = _auth(request)
    if denied:
        return denied
    try:
        student = _student(request)
        data = read_json(request)
        if set(data) - {"type_code", "data"} or "type_code" not in data:
            raise APIError("invalid_fields", "type_code is required; only data is optional.")
        code = data.get("type_code")
        details = data.get("data", "")
        if not isinstance(code, str) or not code.strip():
            raise APIError("invalid_type", "type_code is required.")
        if not isinstance(details, str) or len(details) > 5000:
            raise APIError("invalid_data", "data must be text with at most 5000 characters.")
        kind = Constant.objects.filter(
            category="service_request_type", code=code.strip(), is_active=True
        ).first()
        if kind is None:
            raise APIError("invalid_type", "The selected service type is not available.")
        item = StudentServiceRequest.objects.create(
            service_requester=student,
            service_request_kind=kind,
            service_request_data=details.strip(),
            service_decision_state=_initial_review_status(),
        )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"request": _payload(item)}, status=201)


@require_GET
def service_request_detail_view(request, request_id):
    denied = _auth(request)
    if denied:
        return denied
    try:
        student = _student(request)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    item = get_object_or_404(StudentServiceRequest.objects.select_related("service_request_kind", "service_decision_state"), pk=request_id, service_requester=student)
    return JsonResponse({"request": _payload(item)})


@require_GET
def service_management_queue_view(request):
    """Queue for education officers and system administrators."""
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    from apps.core.accounts.services import current_account_role
    role = current_account_role(request)
    if role not in {"admin", "education_officer"}:
        return error_response("permission_denied", "The active account cannot access this service queue.", 403)
    items = (StudentServiceRequest.objects.select_related(
        "service_request_kind", "service_decision_state", "service_requester",
        "service_requester__person", "service_requester__field",
    ).order_by("-student_service_case_key"))
    return JsonResponse({"requests": [
        {**_payload(item), "student_name": item.service_requester.person.full_name,
         "field": item.service_requester.field.field_name}
        for item in items
    ]})

from datetime import date

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST

from apps.core.accounts.services import current_student
from apps.core.accounts.permissions import account_role_required
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Constant, Internship


def _student(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _data(item):
    return {"id": item.pk, "request_type": ({"code": item.request_type.code, "label": item.request_type.label} if item.request_type_id else None), "company_name": item.company_name, "start_date": item.intern_start_date.isoformat(), "duration_hours": item.duration_hours, "status": ({"code": item.status.code, "label": item.status.label} if item.status_id else None), "created_at": item.created_at.isoformat(), "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None}


@require_GET
def internship_list_view(request):
    student, error = _student(request)
    if error:
        return error
    rows = Internship.objects.filter(student=student).select_related("request_type", "status").order_by("-created_at")
    return JsonResponse({"internships": [_data(row) for row in rows]})


@require_POST
def internship_create_view(request):
    student, error = _student(request)
    if error:
        return error
    try:
        payload = read_json(request)
        if set(payload) != {"request_type", "company_name", "start_date", "duration_hours"}:
            raise APIError("invalid_fields", "Only request_type, company_name, start_date and duration_hours are accepted.")
        code, company, raw_date, raw_hours = payload.get("request_type"), payload.get("company_name"), payload.get("start_date"), payload.get("duration_hours")
        if not isinstance(code, str) or not code.strip():
            raise APIError("invalid_request_type", "request_type code is required.")
        request_type = Constant.objects.filter(category="internship_request_type", code=code.strip(), is_active=True).first()
        if request_type is None:
            raise APIError("invalid_request_type", "The selected internship request type is unavailable.")
        if not isinstance(company, str) or not company.strip() or len(company.strip()) > 255:
            raise APIError("invalid_company", "company_name is required and must be at most 255 characters.")
        start_date = parse_date(raw_date) if isinstance(raw_date, str) else None
        if start_date is None or start_date < date.today():
            raise APIError("invalid_start_date", "start_date must be a valid date that is not in the past.")
        if isinstance(raw_hours, bool) or not isinstance(raw_hours, int) or not 1 <= raw_hours <= 20000:
            raise APIError("invalid_duration", "duration_hours must be an integer from 1 to 20000.")
        status = Constant.objects.filter(category="review_status", code="pending", is_active=True).first() or Constant.objects.filter(category="review_status", code="submitted", is_active=True).first()
        if status is None:
            raise APIError("review_status_unavailable", "The initial review status is not configured.", 503)
        item = Internship.objects.create(student=student, request_type=request_type, company_name=company.strip(), intern_start_date=start_date, duration_hours=raw_hours, status=status)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"internship": _data(item)}, status=201)


@require_GET
@account_role_required("student_affairs_officer", "admin")
def internship_management_queue_view(request):
    """Management queue for active student-affairs/admin role accounts."""
    rows = Internship.objects.select_related(
        "student__person", "request_type", "status"
    ).order_by("-created_at", "-pk")
    return JsonResponse({
        "count": rows.count(),
        "internships": [
            {
                **_data(item),
                "student_code": item.student.student_code,
                "student_name": item.student.person.full_name,
            }
            for item in rows[:500]
        ],
    })


@require_GET
def internship_detail_view(request, internship_id):
    student, error = _student(request)
    if error:
        return error
    item = get_object_or_404(Internship.objects.select_related("request_type", "status"), pk=internship_id, student=student)
    return JsonResponse({"internship": _data(item)})


# Read-only compatibility surface for the older InternshipRequest table.
# New submissions must use the richer Internship model and its create route.
from apps.core.models import InternshipRequest


def _legacy_request_payload(item):
    return {
        "id": item.pk,
        "student_id": item.student_id,
        "organization_name": item.organization_name,
        "start_date": item.start_date.isoformat(),
        "status": ({"code": item.status.code, "label": item.status.label} if item.status_id else None),
    }


@require_GET
def legacy_requests_view(request):
    student, error = _student(request)
    if error:
        return error
    rows = InternshipRequest.objects.filter(student=student).select_related("status").order_by("-start_date", "-pk")
    return JsonResponse({"legacy_requests": [_legacy_request_payload(item) for item in rows], "count": rows.count(), "read_only": True})


@require_GET
def legacy_request_detail_view(request, request_id):
    student, error = _student(request)
    if error:
        return error
    item = get_object_or_404(InternshipRequest.objects.select_related("status"), pk=request_id, student=student)
    return JsonResponse({"legacy_request": _legacy_request_payload(item), "read_only": True})

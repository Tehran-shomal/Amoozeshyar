from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db import transaction
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST
from apps.core.accounts.services import current_student
from apps.core.accounts.permissions import role_required
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Constant, CounselingAppointment, Teacher


def _student(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _serialize(item):
    status = item.counseling_status
    return {"id": item.pk, "teacher_code": item.counseling_teacher_link.teacher_code,
            "teacher_name": item.counseling_teacher_link.person.full_name,
            "date": item.counseling_date.isoformat(), "topic": item.counseling_topic,
            "description": item.counseling_description,
            "status": ({"code": status.code, "label": status.label} if status else None)}


@require_GET
def teachers_view(request):
    student, error = _student(request)
    if error:
        return error
    teachers = Teacher.objects.select_related("person").order_by("teacher_code")
    return JsonResponse({"teachers": [{"id": t.pk, "code": t.teacher_code, "name": t.person.full_name} for t in teachers]})


@require_GET
def appointments_view(request):
    student, error = _student(request)
    if error:
        return error
    rows = CounselingAppointment.objects.filter(counseling_student_link=student).select_related("counseling_teacher_link__person", "counseling_status")
    return JsonResponse({"appointments": [_serialize(x) for x in rows]})


@require_POST
def create_appointment_view(request):
    student, error = _student(request)
    if error:
        return error
    try:
        data = read_json(request)
        if set(data) - {"teacher_id", "date", "topic", "description"} or not {"teacher_id", "date", "topic"}.issubset(data):
            raise APIError("invalid_fields", "teacher_id, date and topic are required; description is optional.")
        teacher_id, raw_date = data.get("teacher_id"), data.get("date")
        topic, description = data.get("topic"), data.get("description", "")
        if isinstance(teacher_id, bool) or not str(teacher_id).isdigit():
            raise APIError("invalid_teacher", "A valid teacher_id is required.")
        teacher = Teacher.objects.filter(pk=int(teacher_id)).first()
        if teacher is None:
            raise APIError("teacher_not_found", "The selected teacher does not exist.", 404)
        appointment_date = parse_datetime(raw_date) if isinstance(raw_date, str) else None
        if appointment_date is None or timezone.is_naive(appointment_date):
            raise APIError("invalid_date", "date must be an ISO-8601 datetime with timezone.")
        if appointment_date <= timezone.now():
            raise APIError("invalid_date", "Appointment date must be in the future.")
        if not isinstance(topic, str) or not topic.strip() or len(topic.strip()) > 255:
            raise APIError("invalid_topic", "topic is required and must be at most 255 characters.")
        if not isinstance(description, str) or len(description) > 5000:
            raise APIError("invalid_description", "description must be text with at most 5000 characters.")
        scheduled = Constant.objects.filter(category="counseling_status", code="scheduled", is_active=True).first()
        if scheduled is None:
            raise APIError("counseling_status_unavailable", "The scheduled status is not configured.", 503)
        conflict = CounselingAppointment.objects.filter(counseling_teacher_link=teacher, counseling_date=appointment_date, counseling_status__code="scheduled").exists()
        if conflict:
            raise APIError("appointment_unavailable", "The selected teacher is already booked at this time.", 409)
        item = CounselingAppointment.objects.create(counseling_student_link=student,
            counseling_teacher_link=teacher, counseling_date=appointment_date,
            counseling_topic=topic.strip(), counseling_description=description.strip(), counseling_status=scheduled)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"appointment": _serialize(item)}, status=201)


@require_GET
def appointment_detail_view(request, appointment_id):
    student, error = _student(request)
    if error:
        return error
    item = get_object_or_404(CounselingAppointment.objects.select_related("counseling_teacher_link__person", "counseling_status"),
        pk=appointment_id, counseling_student_link=student)
    return JsonResponse({"appointment": _serialize(item)})


@require_GET
@role_required("professor")
def assigned_appointments_view(request):
    teacher = Teacher.objects.filter(person=request.user).first()
    if teacher is None:
        return error_response("teacher_profile_not_found", "Teacher profile not found.", 404)
    rows = (
        CounselingAppointment.objects
        .filter(counseling_teacher_link=teacher)
        .select_related("counseling_student_link__person", "counseling_status")
        .order_by("counseling_date", "pk")
    )
    return JsonResponse({
        "appointments": [
            {**_serialize(item), "student_id": item.counseling_student_link_id,
             "student_code": item.counseling_student_link.student_code,
             "student_name": item.counseling_student_link.person.full_name}
            for item in rows
        ]
    })


@require_POST
@role_required("professor")
def update_appointment_status_view(request, appointment_id):
    teacher = Teacher.objects.filter(person=request.user).first()
    if teacher is None:
        return error_response("teacher_profile_not_found", "Teacher profile not found.", 404)
    try:
        data = read_json(request)
        if set(data) != {"status_code"}:
            raise APIError("invalid_fields", "Only status_code is accepted.")
        status_code = data.get("status_code")
        if status_code not in {"completed", "cancelled", "rejected"}:
            raise APIError("invalid_status", "status_code must be completed, cancelled or rejected.")
        with transaction.atomic():
            item = get_object_or_404(
                CounselingAppointment.objects.select_for_update().select_related("counseling_teacher_link__person", "counseling_status"),
                pk=appointment_id, counseling_teacher_link=teacher,
            )
            if item.counseling_status is None or item.counseling_status.code != "scheduled":
                raise APIError("invalid_transition", "Only scheduled appointments can be changed.", 409)
            if status_code == "completed" and item.counseling_date > timezone.now():
                raise APIError("appointment_not_finished", "A future appointment cannot be marked completed.", 409)
            target_status = Constant.objects.filter(
                category="counseling_status", code=status_code, is_active=True
            ).first()
            if target_status is None:
                raise APIError("status_unavailable", "The requested counseling status is not configured.", 503)
            item.counseling_status = target_status
            item.save(update_fields=["counseling_status"])
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"appointment": _serialize(item)})

"""Role-protected APIs for constants, roles, class groups, online classes and parking."""
from datetime import datetime
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.core.accounts.permissions import account_role_required
from apps.core.accounts.services import current_student, current_account_role, _normalize_role
from apps.core.api import APIError, error_response, read_json
from apps.core.models import (
    AcademicManagementScope, Constant, Department, Faculty, LessonGroups, OnlineClass,
    ParkingPasses, Person, Role, Teacher, CourseOffering, Enrollment, UserAccount,
)


def _text(payload, key, maximum, required=True, current=None):
    if key not in payload:
        if current is not None:
            return current
        if not required:
            return ""
        raise APIError("missing_field", f"{key} is required.")
    value = payload[key]
    if not isinstance(value, str) or (required and not value.strip()) or len(value.strip()) > maximum:
        raise APIError("invalid_field", f"{key} must be a valid string of at most {maximum} characters.")
    return value.strip()


def _bool(payload, key, default):
    value = payload.get(key, default)
    if not isinstance(value, bool):
        raise APIError("invalid_field", f"{key} must be a boolean.")
    return value


def _integer(value, field, minimum=1):
    if isinstance(value, bool):
        raise APIError("invalid_field", f"{field} must be an integer.")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise APIError("invalid_field", f"{field} must be an integer.")
    if str(result) != str(value).strip() or result < minimum:
        raise APIError("invalid_field", f"{field} must be an integer >= {minimum}.")
    return result


def _error(exc):
    return error_response(exc.code, exc.message, exc.status_code)


def _constant_data(row):
    return {"id": row.pk, "category": row.category, "code": row.code, "label": row.label, "is_active": row.is_active}


@require_GET
def constant_list_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    rows = Constant.objects.filter(is_active=True)
    category = request.GET.get("category", "").strip()
    if category:
        rows = rows.filter(category=category)
    return JsonResponse({"constants": [_constant_data(row) for row in rows]})


@require_GET
@account_role_required("admin")
def constant_admin_list_view(request):
    rows = Constant.objects.all()
    category = request.GET.get("category", "").strip()
    if category:
        rows = rows.filter(category=category)
    return JsonResponse({"constants": [_constant_data(row) for row in rows]})


@require_POST
@account_role_required("admin")
def constant_create_view(request):
    try:
        data = read_json(request)
        if set(data) - {"category", "code", "label", "is_active"}:
            raise APIError("invalid_fields", "Only category, code, label and is_active are accepted.")
        row = Constant.objects.create(category=_text(data, "category", 50), code=_text(data, "code", 50), label=_text(data, "label", 100), is_active=_bool(data, "is_active", True))
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("constant_already_exists", "A constant with this category and code already exists.", 409)
    return JsonResponse({"constant": _constant_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
@account_role_required("admin")
def constant_update_view(request, constant_id):
    row = get_object_or_404(Constant, pk=constant_id)
    try:
        data = read_json(request)
        if set(data) - {"category", "code", "label", "is_active"}:
            raise APIError("invalid_fields", "Only category, code, label and is_active are accepted.")
        row.category = _text(data, "category", 50, current=row.category)
        row.code = _text(data, "code", 50, current=row.code)
        row.label = _text(data, "label", 100, current=row.label)
        row.is_active = _bool(data, "is_active", row.is_active)
        row.save(update_fields=["category", "code", "label", "is_active"])
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("constant_already_exists", "A constant with this category and code already exists.", 409)
    return JsonResponse({"constant": _constant_data(row)})


def _role_data(row):
    return {"id": row.pk, "role_name": row.role_name, "description": row.description, "is_active": row.is_active, "created_at": row.created_at.isoformat()}


@require_GET
@account_role_required("admin")
def role_list_view(request):
    return JsonResponse({"roles": [_role_data(row) for row in Role.objects.order_by("role_name")]})


@require_POST
@account_role_required("admin")
def role_create_view(request):
    try:
        data = read_json(request)
        if set(data) - {"role_name", "description", "is_active"}:
            raise APIError("invalid_fields", "Only role_name, description and is_active are accepted.")
        role_name = _text(data, "role_name", 100)
        if Role.objects.filter(role_name__iexact=role_name).exists():
            raise APIError("role_already_exists", "A role with this name already exists.", 409)
        row = Role.objects.create(role_name=role_name, description=_text(data, "description", 100, required=False), is_active=_bool(data, "is_active", True))
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"role": _role_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
@account_role_required("admin")
def role_update_view(request, role_id):
    row = get_object_or_404(Role, pk=role_id)
    try:
        data = read_json(request)
        if set(data) - {"role_name", "description", "is_active"}:
            raise APIError("invalid_fields", "Only role_name, description and is_active are accepted.")
        new_role_name = _text(data, "role_name", 100, current=row.role_name)
        if Role.objects.filter(role_name__iexact=new_role_name).exclude(pk=row.pk).exists():
            raise APIError("role_already_exists", "A role with this name already exists.", 409)
        row.role_name = new_role_name
        row.description = _text(data, "description", 100, required=False, current=row.description or "")
        row.is_active = _bool(data, "is_active", row.is_active)
        row.save(update_fields=["role_name", "description", "is_active"])
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"role": _role_data(row)})


def _group_data(row):
    return {"id": row.pk, "name": row.name, "teacher_id": row.teacher_id, "teacher_name": row.teacher.person.full_name, "created_by_id": row.created_by_id, "members": list(row.members.values_list("pk", flat=True)), "is_active": row.is_active, "created_at": row.created_at.isoformat()}


@require_GET
def lesson_group_list_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    teacher = Teacher.objects.filter(person=request.user).first()
    is_admin = request.user.is_superuser or current_account_role(request) == "admin"
    rows = LessonGroups.objects.select_related("teacher__person", "created_by")
    if not is_admin:
        if teacher:
            rows = rows.filter(teacher=teacher)
        else:
            return error_response("permission_denied", "Only a teacher or administrator can access class groups.", 403)
    return JsonResponse({"lesson_groups": [_group_data(row) for row in rows.order_by("name")]})


@require_POST
@account_role_required("admin")
def lesson_group_create_view(request):
    try:
        data = read_json(request)
        teacher = get_object_or_404(Teacher, pk=_integer(data.get("teacher_id"), "teacher_id"))
        member_ids = data.get("member_ids", [])
        if not isinstance(member_ids, list) or any(isinstance(x, bool) or not str(x).isdigit() for x in member_ids):
            raise APIError("invalid_members", "member_ids must be a list of person IDs.")
        members = list(Person.objects.filter(pk__in=member_ids))
        if len({int(x) for x in member_ids}) != len(members):
            raise APIError("invalid_members", "One or more members do not exist.")
        row = LessonGroups.objects.create(name=_text(data, "name", 50), teacher=teacher, created_by=request.user, is_active=_bool(data, "is_active", True))
        row.members.set(members)
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"lesson_group": _group_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
@account_role_required("admin")
def lesson_group_update_view(request, group_id):
    row = get_object_or_404(LessonGroups.objects.select_related("teacher__person", "created_by"), pk=group_id)
    try:
        data = read_json(request)
        name = _text(data, "name", 50, current=row.name)
        teacher = row.teacher
        if "teacher_id" in data:
            teacher = get_object_or_404(Teacher, pk=_integer(data["teacher_id"], "teacher_id"))
        is_active = _bool(data, "is_active", row.is_active)
        members = None
        if "member_ids" in data:
            ids = data["member_ids"]
            if not isinstance(ids, list) or any(isinstance(x, bool) or not str(x).isdigit() for x in ids):
                raise APIError("invalid_members", "member_ids must be a list of person IDs.")
            members = list(Person.objects.filter(pk__in=ids))
            if len(set(map(int, ids))) != len(members):
                raise APIError("invalid_members", "One or more members do not exist.")
        row.name, row.teacher, row.is_active = name, teacher, is_active
        row.save()
        if members is not None:
            row.members.set(members)
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"lesson_group": _group_data(row)})

@require_http_methods(["DELETE"])
@account_role_required("admin")
def lesson_group_delete_view(request, group_id):
    row = get_object_or_404(LessonGroups, pk=group_id)
    row.delete()
    return JsonResponse({"deleted": True})


def _parking_data(row):
    return {"id": row.pk, "code": row.parking_pass_code, "owner_id": row.owner_id, "owner_name": row.owner.full_name, "acquisition_date": row.aquisition_date.isoformat(), "expiration_date": row.expiration_date.isoformat(), "charge": row.charge, "remaining_days": row.remaining_days}


@require_GET
def parking_pass_list_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    rows = ParkingPasses.objects.select_related("owner")
    if not (request.user.is_superuser or current_account_role(request) == "admin"):
        rows = rows.filter(owner=request.user)
    return JsonResponse({"parking_passes": [_parking_data(row) for row in rows]})


@require_POST
@account_role_required("admin")
def parking_pass_create_view(request):
    try:
        data = read_json(request)
        owner = get_object_or_404(Person, pk=_integer(data.get("owner_id"), "owner_id"))
        expiry = parse_date(data.get("expiration_date", ""))
        if expiry is None:
            raise APIError("invalid_expiration_date", "expiration_date must use YYYY-MM-DD format.")
        charge = _integer(data.get("charge", 0), "charge", minimum=0)
        row = ParkingPasses.objects.create(parking_pass_code=_text(data, "code", 50), owner=owner, expiration_date=expiry, charge=charge)
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("parking_pass_conflict", "The code or owner already has a parking pass.", 409)
    return JsonResponse({"parking_pass": _parking_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
@account_role_required("admin")
def parking_pass_update_view(request, pass_id):
    row = get_object_or_404(ParkingPasses.objects.select_related("owner"), pk=pass_id)
    try:
        data = read_json(request)
        row.parking_pass_code = _text(data, "code", 50, current=row.parking_pass_code)
        if "owner_id" in data:
            row.owner = get_object_or_404(Person, pk=_integer(data["owner_id"], "owner_id"))
        if "expiration_date" in data:
            row.expiration_date = parse_date(data["expiration_date"]) if isinstance(data["expiration_date"], str) else None
            if row.expiration_date is None:
                raise APIError("invalid_expiration_date", "expiration_date must use YYYY-MM-DD format.")
        if "charge" in data:
            row.charge = _integer(data["charge"], "charge", minimum=0)
        row.save()
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("parking_pass_conflict", "The code or owner already has a parking pass.", 409)
    return JsonResponse({"parking_pass": _parking_data(row)})


def _online_class_data(row):
    return {"id": row.pk, "teacher_id": row.teacher_id, "offering_id": row.offering_id, "title": row.title, "start_at": row.start_at.isoformat(), "end_at": row.end_at.isoformat(), "meeting_link": row.meeting_link, "duration_seconds": int(row.duration.total_seconds()), "is_ongoing": row.is_ongoing}


def _online_class_values(data, instance=None, request=None):
    def val(key, default=None):
        return data.get(key, getattr(instance, key) if instance is not None else default)
    offering_id = _integer(val("offering_id"), "offering_id")
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    teacher = offering.teacher
    if "teacher_id" in data and _integer(data["teacher_id"], "teacher_id") != teacher.pk:
        raise APIError("teacher_offering_mismatch", "The teacher must be the teacher assigned to the course offering.")
    if request is not None:
        caller_teacher = Teacher.objects.filter(person=request.user).first()
        if not request.user.is_superuser and current_account_role(request) != "admin" and (caller_teacher is None or caller_teacher.pk != teacher.pk):
            raise APIError("permission_denied", "Only the assigned teacher or an administrator can manage this session.", 403)
    start_value, end_value = val("start_at", ""), val("end_at", "")
    start = start_value if isinstance(start_value, datetime) else parse_datetime(start_value)
    end = end_value if isinstance(end_value, datetime) else parse_datetime(end_value)
    if start is None or end is None or not timezone.is_aware(start) or not timezone.is_aware(end) or end <= start:
        raise APIError("invalid_schedule", "start_at and end_at must be valid ISO datetimes and end_at must be later.")
    title = _text(data, "title", 200, current=instance.title if instance else None)
    link = _text(data, "meeting_link", 200, current=instance.meeting_link if instance else None)
    try:
        URLValidator(schemes=["https"])(link)
    except ValidationError:
        raise APIError("invalid_meeting_link", "meeting_link must be a valid HTTPS URL.")
    return {"offering": offering, "teacher": teacher, "start_at": start, "end_at": end, "title": title, "meeting_link": link}


@require_GET
def online_class_list_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    rows = OnlineClass.objects.select_related("teacher__person", "offering")
    if not (request.user.is_superuser or current_account_role(request) == "admin"):
        teacher = Teacher.objects.filter(person=request.user).first()
        if teacher:
            rows = rows.filter(teacher=teacher)
        else:
            try:
                student = current_student(request.user)
            except APIError as exc:
                return _error(exc)
            active_enrollments = Enrollment.objects.filter(student=student).filter(
                Q(status__isnull=True) | (~Q(status__code__iexact="dropped") & ~Q(status__code__iexact="cancelled") & ~Q(status__code__iexact="canceled"))
            )
            rows = rows.filter(offering_id__in=active_enrollments.values("offering_id"))
    return JsonResponse({"online_classes": [_online_class_data(row) for row in rows.order_by("start_at")]})


@require_POST
def online_class_create_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        data = read_json(request)
        values = _online_class_values(data, request=request)
        row = OnlineClass.objects.create(**values)
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"online_class": _online_class_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
def online_class_update_view(request, class_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    row = get_object_or_404(OnlineClass, pk=class_id)
    try:
        data = read_json(request)
        values = _online_class_values(data, instance=row, request=request)
        for key, value in values.items():
            setattr(row, key, value)
        row.save()
    except APIError as exc:
        return _error(exc)
    return JsonResponse({"online_class": _online_class_data(row)})


@require_http_methods(["DELETE"])
def online_class_delete_view(request, class_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    row = get_object_or_404(OnlineClass, pk=class_id)
    teacher = Teacher.objects.filter(person=request.user).first()
    if not request.user.is_superuser and current_account_role(request) != "admin" and (teacher is None or teacher.pk != row.teacher_id):
        return error_response("permission_denied", "Only the assigned teacher or an administrator can delete this session.", 403)
    row.delete()
    return JsonResponse({"deleted": True})


# Academic management scope administration ---------------------------------

def _academic_scope_data(row):
    account = row.user_account
    return {
        "id": row.pk,
        "user_account_id": account.pk,
        "username": account.username,
        "person_id": account.person_id,
        "person_name": account.person.full_name,
        "role": account.role.role_name,
        "faculty_id": row.faculty_id,
        "faculty_name": row.faculty.faculty_name if row.faculty_id else None,
        "department_id": row.department_id,
        "department_name": row.department.department_name if row.department_id else None,
        "created_at": row.created_at.isoformat(),
    }


def _academic_scope_values(data, instance=None):
    current_account = instance.user_account if instance else None
    account_id = data.get("user_account_id", current_account.pk if current_account else None)
    if account_id is None:
        raise APIError("missing_field", "user_account_id is required.")
    account = get_object_or_404(
        UserAccount.objects.select_related("role", "person"),
        pk=_integer(account_id, "user_account_id"),
    )
    if not account.is_active or not account.role.is_active:
        raise APIError("inactive_account", "The target user account and role must both be active.")
    role_code = _normalize_role(account.role.role_name)
    if role_code not in {"faculty_manager", "department_manager"}:
        raise APIError("invalid_manager_role", "Only faculty_manager or department_manager accounts can receive an academic scope.")
    existing_scope = AcademicManagementScope.objects.filter(user_account=account)
    if instance is not None:
        existing_scope = existing_scope.exclude(pk=instance.pk)
    if existing_scope.exists():
        raise APIError("academic_scope_conflict", "This account already has an academic management scope.", 409)

    faculty_id = data.get("faculty_id", instance.faculty_id if instance else None)
    department_id = data.get("department_id", instance.department_id if instance else None)
    if (faculty_id is None) == (department_id is None):
        raise APIError("invalid_scope_target", "Exactly one of faculty_id or department_id must be provided.")

    faculty = None
    department = None
    if role_code == "faculty_manager":
        if faculty_id is None or department_id is not None:
            raise APIError("role_scope_mismatch", "A faculty_manager must be assigned to exactly one faculty.")
        faculty = get_object_or_404(Faculty, pk=_integer(faculty_id, "faculty_id"))
        if not faculty.is_active:
            raise APIError("inactive_faculty", "The target faculty must be active.")
    else:
        if department_id is None or faculty_id is not None:
            raise APIError("role_scope_mismatch", "A department_manager must be assigned to exactly one department.")
        department = get_object_or_404(Department.objects.select_related("faculty"), pk=_integer(department_id, "department_id"))
        if not department.is_active or not department.faculty.is_active:
            raise APIError("inactive_department", "The target department and its faculty must both be active.")
    return {"user_account": account, "faculty": faculty, "department": department}


@require_GET
@account_role_required("admin")
def academic_scopes_list_view(request):
    rows = (
        AcademicManagementScope.objects
        .select_related("user_account__person", "user_account__role", "faculty", "department")
        .order_by("user_account__username")
    )
    role = request.GET.get("role", "").strip()
    if role:
        rows = rows.filter(user_account__role__role_name__iexact=role)
    return JsonResponse({"academic_scopes": [_academic_scope_data(row) for row in rows]})


@require_POST
@account_role_required("admin")
def academic_scope_create_view(request):
    try:
        data = read_json(request)
        values = _academic_scope_values(data)
        row = AcademicManagementScope(**values)
        row.full_clean()
        row.save()
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("academic_scope_conflict", "This account already has an academic management scope.", 409)
    except ValidationError as exc:
        return error_response("invalid_academic_scope", "; ".join(exc.messages), 400)
    return JsonResponse({"academic_scope": _academic_scope_data(row)}, status=201)


@require_http_methods(["PATCH", "PUT"])
@account_role_required("admin")
def academic_scope_update_view(request, scope_id):
    row = get_object_or_404(
        AcademicManagementScope.objects.select_related("user_account__person", "user_account__role", "faculty", "department"),
        pk=scope_id,
    )
    try:
        data = read_json(request)
        values = _academic_scope_values(data, instance=row)
        for key, value in values.items():
            setattr(row, key, value)
        row.full_clean()
        row.save()
    except APIError as exc:
        return _error(exc)
    except IntegrityError:
        return error_response("academic_scope_conflict", "This account already has an academic management scope.", 409)
    except ValidationError as exc:
        return error_response("invalid_academic_scope", "; ".join(exc.messages), 400)
    return JsonResponse({"academic_scope": _academic_scope_data(row)})


@require_http_methods(["DELETE"])
@account_role_required("admin")
def academic_scope_delete_view(request, scope_id):
    row = get_object_or_404(AcademicManagementScope, pk=scope_id)
    row.delete()
    return JsonResponse({"deleted": True})

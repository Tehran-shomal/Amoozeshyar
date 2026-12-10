from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods

from apps.core.accounts.permissions import role_required
from apps.core.api import APIError, error_response, read_json
from apps.core.system_settings.reader import get_pagination_settings
from apps.core.models import Constant, Person, Student, Teacher


def constant_payload(value):
    if value is None:
        return None

    return {
        "id": value.pk,
        "code": value.code,
        "label": value.label,
    }


@require_GET
@role_required("student")
def my_student_profiles_view(request):
    """
    Return the authenticated student's educational profiles.
    """

    students = (
        Student.objects
        .filter(person=request.user)
        .select_related(
            "person",
            "educational_level",
            "field",
            "field__department",
            "status",
            "admission_type",
        )
        .order_by("student_code")
    )

    results = []

    for student in students:
        results.append({
            "id": student.id,
            "student_code": student.student_code,

            "person": {
                "id": student.person_id,
                "full_name": student.person.full_name,
            },

            "educational_level": constant_payload(
                student.educational_level
            ),

            "field": {
                "id": student.field_id,
                "name": student.field.field_name,
                "code": student.field.field_code,
                "department": {
                    "id": student.field.department_id,
                    "name": student.field.department.department_name,
                    "code": student.field.department.department_code,
                },
            },

            "status": constant_payload(student.status),
            "admission_type": constant_payload(student.admission_type),

            "academic": {
                "previous_term_gpa": student.previous_term_gpa,
                "total_gpa": student.total_gpa,
                "passed_units": student.passed_units,
                "completed_terms": student.completed_terms,
                "remaining_terms": student.remaining_terms,
                "is_on_probation": student.is_on_probation,
                "max_allowed_units": student.max_allowed_units,
            },

            "financial": {
                "tuition_debt": student.tuition_debt,
                "can_register_courses": student.can_register_courses,
            },

            "application_date": student.application_date,
        })

    return JsonResponse({
        "success": True,
        "count": len(results),
        "results": results,
    })
@require_GET
@role_required("admin")
def students_list_view(request):
    """
    Return a searchable, filterable and paginated list of students.

    Supported query parameters:
        search
        student_code
        educational_level
        status
        field
        department
        page
        page_size
    """

    students = (
        Student.objects
        .select_related(
            "person",
            "educational_level",
            "field",
            "field__department",
            "status",
            "admission_type",
        )
        .order_by("student_code")
    )

    # General search: student code, first name, last name,
    # username and email.
    search = request.GET.get("search", "").strip()

    if search:
        students = students.filter(
            Q(student_code__icontains=search)
            | Q(person__first_name__icontains=search)
            | Q(person__last_name__icontains=search)
            | Q(person__username__icontains=search)
            | Q(person__email__icontains=search)
        )

    # Exact student code filter.
    student_code = request.GET.get("student_code", "").strip()

    if student_code:
        students = students.filter(student_code__iexact=student_code)

    # Educational level: accepts database ID or constant code/label.
    educational_level = request.GET.get("educational_level", "").strip()

    if educational_level:
        level_filter = Q(educational_level__code__iexact=educational_level)

        if educational_level.isdigit():
            level_filter |= Q(educational_level_id=int(educational_level))

        level_filter |= Q(educational_level__label__iexact=educational_level)
        students = students.filter(level_filter)

    # Student status: accepts database ID or constant code/label.
    status = request.GET.get("status", "").strip()

    if status:
        status_filter = (
            Q(status__code__iexact=status)
            | Q(status__label__iexact=status)
        )

        if status.isdigit():
            status_filter |= Q(status_id=int(status))

        students = students.filter(status_filter)

    # Field: accepts database ID, field code or field name.
    field = request.GET.get("field", "").strip()

    if field:
        field_filter = (
            Q(field__field_code__iexact=field)
            | Q(field__field_name__icontains=field)
        )

        if field.isdigit():
            field_filter |= Q(field_id=int(field))

        students = students.filter(field_filter)

    # Department: accepts database ID, department code or department name.
    department = request.GET.get("department", "").strip()

    if department:
        department_filter = (
            Q(field__department__department_code__iexact=department)
            | Q(field__department__department_name__icontains=department)
        )

        if department.isdigit():
            department_filter |= Q(field__department_id=int(department))

        students = students.filter(department_filter)

    # Read pagination limits from persisted system settings.
    default_page_size, max_page_size = get_pagination_settings()

    # Validate pagination parameters.
    try:
        page_number = int(request.GET.get("page", "1"))
        page_size = int(
            request.GET.get("page_size", str(default_page_size))
        )
    except (TypeError, ValueError):
        return error_response(
            "invalid_pagination",
            "Page and page_size must be valid integers.",
            400,
        )

    if page_number < 1:
        return error_response(
            "invalid_pagination",
            "Page must be greater than zero.",
            400,
        )

    if page_size < 1 or page_size > max_page_size:
        return error_response(
            "invalid_pagination",
            "Page size must be between 1 and 100.",
            400,
        )

    paginator = Paginator(students, page_size)

    try:
        current_page = paginator.page(page_number)
    except (EmptyPage, PageNotAnInteger):
        return error_response(
            "page_not_found",
            "The requested page does not exist.",
            404,
        )

    results = []

    for student in current_page.object_list:
        results.append({
            "id": student.id,
            "student_code": student.student_code,

            "person": {
                "id": student.person_id,
                "username": student.person.username,
                "full_name": student.person.full_name,
                "email": student.person.email,
            },

            "educational_level": constant_payload(
                student.educational_level
            ),

            "field": {
                "id": student.field_id,
                "name": student.field.field_name,
                "code": student.field.field_code,
                "department": {
                    "id": student.field.department_id,
                    "name": student.field.department.department_name,
                    "code": student.field.department.department_code,
                },
            },

            "status": constant_payload(student.status),
            "admission_type": constant_payload(student.admission_type),

            "academic": {
                "total_gpa": student.total_gpa,
                "passed_units": student.passed_units,
                "completed_terms": student.completed_terms,
            },

            "financial": {
                "tuition_debt": student.tuition_debt,
            },

            "application_date": student.application_date,
        })

    return JsonResponse({
        "success": True,
        "count": len(results),
        "total_count": paginator.count,
        "pagination": {
            "page": current_page.number,
            "page_size": page_size,
            "total_pages": paginator.num_pages,
            "has_next": current_page.has_next(),
            "has_previous": current_page.has_previous(),
        },
        "results": results,
    })

@require_GET
@role_required("admin")
def student_detail_view(request, student_id):
    student = get_object_or_404(
        Student.objects.select_related(
            "person",
            "educational_level",
            "field",
            "field__department",
            "status",
            "admission_type",
        ),
        pk=student_id,
    )

    return JsonResponse({
        "success": True,
        "student": {
            "id": student.id,
            "student_code": student.student_code,

            "person": {
                "id": student.person_id,
                "username": student.person.username,
                "full_name": student.person.full_name,
                "email": student.person.email,
            },

            "educational_level": constant_payload(
                student.educational_level
            ),

            "field": {
                "id": student.field_id,
                "name": student.field.field_name,
                "code": student.field.field_code,
                "department": {
                    "id": student.field.department_id,
                    "name": student.field.department.department_name,
                    "code": student.field.department.department_code,
                },
            },

            "status": constant_payload(student.status),
            "admission_type": constant_payload(student.admission_type),

            "academic": {
                "previous_term_gpa": student.previous_term_gpa,
                "total_gpa": student.total_gpa,
                "passed_units": student.passed_units,
                "completed_terms": student.completed_terms,
                "remaining_terms": student.remaining_terms,
                "is_on_probation": student.is_on_probation,
                "max_allowed_units": student.max_allowed_units,
            },

            "financial": {
                "tuition_debt": student.tuition_debt,
                "can_register_courses": student.can_register_courses,
            },

            "application_date": student.application_date,
        },
    })



# =========================================================
# TEACHER APIs
# =========================================================

def teacher_payload(teacher):
    """
    Serialize a teacher without exposing sensitive personal data.
    """

    return {
        "id": teacher.pk,
        "teacher_code": teacher.teacher_code,

        "person": {
            "id": teacher.person_id,
            "username": teacher.person.username,
            "full_name": teacher.person.full_name,
            "email": teacher.person.email,
        },

        "department": {
            "id": teacher.department_id,
            "name": teacher.department.department_name,
            "code": teacher.department.department_code,

            "faculty": {
                "id": teacher.department.faculty_id,
                "name": teacher.department.faculty.faculty_name,
                "code": teacher.department.faculty.faculty_code,
            },
        },

        "academic_rank": constant_payload(teacher.academic_rank),

        "hire_date": teacher.hire_date,
        "years_of_service": teacher.years_of_service,
    }


@require_GET
@role_required("professor")
def my_teacher_profile_view(request):
    """
    Return the authenticated professor's profile.
    """

    teacher = get_object_or_404(
        Teacher.objects.select_related(
            "person",
            "department",
            "department__faculty",
            "academic_rank",
        ),
        person=request.user,
    )

    return JsonResponse({
        "success": True,
        "teacher": teacher_payload(teacher),
    })


@require_GET
@role_required("admin")
def teachers_list_view(request):
    """
    Return a searchable, filterable and paginated list of teachers.

    Supported query parameters:
        search
        teacher_code
        department
        academic_rank
        page
        page_size
    """

    teachers = (
        Teacher.objects
        .select_related(
            "person",
            "department",
            "department__faculty",
            "academic_rank",
        )
        .order_by("teacher_code")
    )

    # General search.
    search = request.GET.get("search", "").strip()

    if search:
        teachers = teachers.filter(
            Q(teacher_code__icontains=search)
            | Q(person__first_name__icontains=search)
            | Q(person__last_name__icontains=search)
            | Q(person__username__icontains=search)
            | Q(person__email__icontains=search)
        )

    # Exact teacher code filter.
    teacher_code = request.GET.get("teacher_code", "").strip()

    if teacher_code:
        teachers = teachers.filter(
            teacher_code__iexact=teacher_code
        )

    # Department filter: accepts ID, department code or department name.
    department = request.GET.get("department", "").strip()

    if department:
        department_filter = (
            Q(department__department_code__iexact=department)
            | Q(department__department_name__icontains=department)
        )

        if department.isdigit():
            department_filter |= Q(department_id=int(department))

        teachers = teachers.filter(department_filter)

    # Academic rank filter: accepts ID, constant code or label.
    academic_rank = request.GET.get("academic_rank", "").strip()

    if academic_rank:
        rank_filter = (
            Q(academic_rank__code__iexact=academic_rank)
            | Q(academic_rank__label__iexact=academic_rank)
        )

        if academic_rank.isdigit():
            rank_filter |= Q(academic_rank_id=int(academic_rank))

        teachers = teachers.filter(rank_filter)

    # Read pagination limits from persisted system settings.
    default_page_size, max_page_size = get_pagination_settings()

    # Validate pagination parameters.
    try:
        page_number = int(request.GET.get("page", "1"))
        page_size = int(
            request.GET.get("page_size", str(default_page_size))
        )
    except (TypeError, ValueError):
        return error_response(
            "invalid_pagination",
            "Page and page_size must be valid integers.",
            400,
        )

    if page_number < 1:
        return error_response(
            "invalid_pagination",
            "Page must be greater than zero.",
            400,
        )

    if page_size < 1 or page_size > max_page_size:
        return error_response(
            "invalid_pagination",
            "Page size must be between 1 and 100.",
            400,
        )

    paginator = Paginator(teachers, page_size)

    try:
        current_page = paginator.page(page_number)
    except (EmptyPage, PageNotAnInteger):
        return error_response(
            "page_not_found",
            "The requested page does not exist.",
            404,
        )

    results = [
        teacher_payload(teacher)
        for teacher in current_page.object_list
    ]

    return JsonResponse({
        "success": True,
        "count": len(results),
        "total_count": paginator.count,
        "pagination": {
            "page": current_page.number,
            "page_size": page_size,
            "total_pages": paginator.num_pages,
            "has_next": current_page.has_next(),
            "has_previous": current_page.has_previous(),
        },
        "results": results,
    })


@require_GET
@role_required("admin")
def teacher_detail_view(request, teacher_id):
    """
    Return the details of a specific teacher.
    """

    teacher = get_object_or_404(
        Teacher.objects.select_related(
            "person",
            "department",
            "department__faculty",
            "academic_rank",
        ),
        pk=teacher_id,
    )

    return JsonResponse({
        "success": True,
        "teacher": teacher_payload(teacher),
    })

# =========================================================
# TEACHER APIs
# =========================================================


# Administrative person directory. Deliberately excludes national ID,
# birth date/place, address, profile image path and authentication fields.
from apps.core.accounts.permissions import role_required
from apps.core.accounts.services import role_codes_for



def _self_preferences_payload(person):
    return {
        "id": person.pk,
        "full_name": person.full_name,
        "email": person.email,
        "is_notification_enabled": person.is_notification_enabled,
        "preferred_language": constant_payload(person.preferred_language),
    }


@require_http_methods(["GET", "PATCH"])
def my_preferences_view(request):
    """Read or update only the authenticated person's own preferences."""
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)

    person = request.user
    if request.method == "PATCH":
        try:
            payload = read_json(request)
        except APIError as error:
            return error_response(error.code, error.message, error.status_code)

        allowed_fields = {"is_notification_enabled", "preferred_language_id"}
        if set(payload) - allowed_fields:
            return error_response("unsupported_fields", "Only notification and language preferences can be changed.", 400)
        if not payload:
            return error_response("empty_update", "At least one supported field is required.", 400)

        if "is_notification_enabled" in payload:
            enabled = payload["is_notification_enabled"]
            if not isinstance(enabled, bool):
                return error_response("invalid_notification_setting", "is_notification_enabled must be a boolean.", 400)
            person.is_notification_enabled = enabled

        if "preferred_language_id" in payload:
            language_id = payload["preferred_language_id"]
            if language_id in (None, ""):
                person.preferred_language = None
            else:
                try:
                    language_id = int(language_id)
                except (TypeError, ValueError):
                    return error_response("invalid_language", "preferred_language_id must identify an active language.", 400)
                language = Constant.objects.filter(pk=language_id, category="language", is_active=True).first()
                if language is None:
                    return error_response("invalid_language", "The selected language is unavailable.", 400)
                person.preferred_language = language

        person.save(update_fields=["is_notification_enabled", "preferred_language", "updated_at"])

    person.refresh_from_db(fields=["is_notification_enabled", "preferred_language"])
    return JsonResponse({"profile": _self_preferences_payload(person)})

def person_directory_payload(person):
    student_records = list(person.student_records.order_by("student_code").values("id", "student_code"))
    teacher = getattr(person, "teacher", None)
    return {
        "id": person.pk,
        "username": person.username,
        "first_name": person.first_name,
        "last_name": person.last_name,
        "full_name": person.full_name,
        "email": person.email,
        "is_active": person.is_active,
        "roles": sorted(role_codes_for(person)),
        "students": student_records,
        "teacher": ({"id": teacher.pk, "teacher_code": teacher.teacher_code} if teacher else None),
        "date_joined": person.date_joined,
        "updated_at": person.updated_at,
    }


@require_GET
@role_required("admin")
def people_directory_view(request):
    search = request.GET.get("search", "").strip()
    people = Person.objects.all().order_by("last_name", "first_name", "pk")
    if search:
        people = people.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(student_records__student_code__icontains=search)
            | Q(teacher__teacher_code__icontains=search)
        ).distinct()
    try:
        page = int(request.GET.get("page", "1"))
        page_size = int(request.GET.get("page_size", "25"))
    except (TypeError, ValueError):
        return error_response("invalid_pagination", "page and page_size must be integers.", 400)
    if page < 1 or page_size < 1 or page_size > 100:
        return error_response("invalid_pagination", "page must be positive and page_size must be between 1 and 100.", 400)
    paginator = Paginator(people, page_size)
    try:
        current = paginator.page(page)
    except EmptyPage:
        return error_response("page_not_found", "The requested page does not exist.", 404)
    return JsonResponse({
        "count": len(current.object_list),
        "total_count": paginator.count,
        "pagination": {"page": current.number, "page_size": page_size, "total_pages": paginator.num_pages},
        "results": [person_directory_payload(person) for person in current.object_list],
    })


@require_http_methods(["GET", "PATCH"])
@role_required("admin")
def person_directory_detail_view(request, person_id):
    person = get_object_or_404(Person.objects.prefetch_related("student_records"), pk=person_id)

    if request.method == "PATCH":
        try:
            payload = read_json(request)
        except APIError as error:
            return error_response(error.code, error.message, error.status_code)

        # This endpoint intentionally changes preferences only. Identity,
        # authentication, contact, and demographic fields require a separately
        # audited workflow and are never accepted here.
        allowed_fields = {"is_notification_enabled", "preferred_language_id"}
        unknown_fields = set(payload) - allowed_fields
        if unknown_fields:
            return error_response(
                "unsupported_fields",
                "Only notification and language preferences can be changed through this endpoint.",
                400,
            )
        if not payload:
            return error_response("empty_update", "At least one supported field is required.", 400)

        if "is_notification_enabled" in payload:
            value = payload["is_notification_enabled"]
            if not isinstance(value, bool):
                return error_response("invalid_notification_setting", "is_notification_enabled must be a boolean.", 400)
            person.is_notification_enabled = value

        if "preferred_language_id" in payload:
            language_id = payload["preferred_language_id"]
            if language_id in (None, ""):
                person.preferred_language = None
            else:
                try:
                    language_id = int(language_id)
                except (TypeError, ValueError):
                    return error_response("invalid_language", "preferred_language_id must identify an active language.", 400)
                language = Constant.objects.filter(
                    pk=language_id, category="language", is_active=True
                ).first()
                if language is None:
                    return error_response("invalid_language", "The selected language is unavailable.", 400)
                person.preferred_language = language

        person.save(update_fields=["is_notification_enabled", "preferred_language", "updated_at"])

    return JsonResponse({"person": person_directory_payload(person)})

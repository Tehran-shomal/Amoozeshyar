"""Session-authenticated JSON API views for communications."""

from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.core.api import APIError, error_response, read_json
from apps.core.accounts.permissions import account_role_required
from apps.core.accounts.services import ROLE_ALIASES, current_user_account
from apps.core.enrollment.services import active_enrollments
from apps.core.models import Communication, Constant, CourseOffering, Enrollment, Student, UserAccount
from apps.core.system_settings.reader import get_pagination_settings
from apps.core.communication.services import (
    communications_for_inbox,
    communications_for_outbox,
    get_communication_for_person,
    mark_communication_read,
    mark_communication_unread,
    send_communication,
)


def _authentication_error(request):
    """Return an authentication error for anonymous users."""
    if not request.user.is_authenticated:
        return error_response(
            "authentication_required",
            "Authentication is required.",
            401,
        )
    return None


def _account_payload(account):
    """Serialize an account without exposing its password."""
    return {
        "id": account.pk,
        "username": account.username,
        "person_id": account.person_id,
        "full_name": account.person.full_name,
        "role": account.role.role_name,
    }


def _communication_payload(communication):
    """Serialize a communication and its safe related information."""
    return {
        "id": communication.communication_id,
        "sender": _account_payload(communication.sender),
        "receiver": _account_payload(communication.receiver),
        "subject": communication.subject,
        "message_body": communication.message_body,
        "communication_type": (
            {
                "code": communication.communication_type.code,
                "label": communication.communication_type.label,
            }
            if communication.communication_type_id
            else None
        ),
        "status": (
            {
                "code": communication.status.code,
                "label": communication.status.label,
            }
            if communication.status_id
            else None
        ),
        "is_read": communication.is_read,
        "sent_at": communication.sent_at.isoformat(),
        "read_at": (
            communication.read_at.isoformat()
            if communication.read_at
            else None
        ),
    }


def _paginated_communications(queryset, request):
    """Apply search and pagination to a communication queryset."""
    search = request.GET.get("search", "").strip()

    communication_type_code = request.GET.get("communication_type_code", "").strip()
    if communication_type_code:
        queryset = queryset.filter(communication_type__code=communication_type_code)

    if search:
        queryset = queryset.filter(
            Q(subject__icontains=search)
            | Q(message_body__icontains=search)
            | Q(sender__username__icontains=search)
            | Q(receiver__username__icontains=search)
            | Q(sender__person__first_name__icontains=search)
            | Q(sender__person__last_name__icontains=search)
            | Q(receiver__person__first_name__icontains=search)
            | Q(receiver__person__last_name__icontains=search)
        )

    default_page_size, max_page_size = get_pagination_settings()

    try:
        page = int(request.GET.get("page", "1"))
        page_size = int(
            request.GET.get("page_size", str(default_page_size))
        )
    except (TypeError, ValueError):
        raise APIError(
            "invalid_pagination",
            "page and page_size must be integers.",
        )

    if page < 1:
        raise APIError("invalid_page", "page must be greater than zero.")

    if page_size < 1 or page_size > max_page_size:
        raise APIError(
            "invalid_page_size",
            "page_size must be between 1 and 100.",
        )

    total_count = queryset.count()
    start = (page - 1) * page_size
    end = start + page_size

    messages = queryset[start:end]

    return {
        "count": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": (total_count + page_size - 1) // page_size,
        "results": [
            _communication_payload(message)
            for message in messages
        ],
    }


@require_POST
def send_view(request):
    """Send a communication from one of the authenticated person's accounts."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        payload = read_json(request)

        communication = send_communication(
            person=request.user,
            receiver_account_id=payload.get("receiver_account_id"),
            sender_account_id=payload.get("sender_account_id"),
            subject=payload.get("subject"),
            message_body=payload.get("message_body"),
            communication_type_code=payload.get("communication_type_code"),
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse(
        {"communication": _communication_payload(communication)},
        status=201,
    )


@require_GET
def inbox_view(request):
    """List messages received by the authenticated person."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        result = _paginated_communications(
            communications_for_inbox(request.user),
            request,
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse({"inbox": result})


@require_GET
def outbox_view(request):
    """List messages sent by the authenticated person."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        result = _paginated_communications(
            communications_for_outbox(request.user),
            request,
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse({"outbox": result})


@require_GET
def detail_view(request, communication_id):
    """Retrieve a communication visible to the authenticated person."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        communication = get_communication_for_person(
            request.user,
            communication_id,
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse(
        {"communication": _communication_payload(communication)}
    )


@require_POST
def mark_read_view(request, communication_id):
    """Mark a received communication as read."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        communication = mark_communication_read(
            request.user,
            communication_id,
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse(
        {"communication": _communication_payload(communication)}
    )


@require_POST
def mark_unread_view(request, communication_id):
    """Mark a received communication as unread."""
    auth_error = _authentication_error(request)
    if auth_error:
        return auth_error

    try:
        communication = mark_communication_unread(
            request.user,
            communication_id,
        )
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    return JsonResponse(
        {"communication": _communication_payload(communication)}
    )


@require_POST
@account_role_required("professor")
def send_course_announcement_view(request, offering_id):
    """Send one class announcement to active enrolled students of the caller's offering."""
    try:
        payload = read_json(request)
        subject = payload.get("subject")
        message_body = payload.get("message_body")
        if not isinstance(subject, str) or not subject.strip() or len(subject.strip()) > 255:
            raise APIError("invalid_subject", "subject is required and must not exceed 255 characters.")
        if not isinstance(message_body, str) or not message_body.strip() or len(message_body.strip()) > 10000:
            raise APIError("invalid_message_body", "message_body is required and must not exceed 10000 characters.")

        sender = current_user_account(request)
        if sender is None:
            raise APIError("active_account_required", "An active professor account is required.", 403)

        offering = CourseOffering.objects.filter(
            pk=offering_id, teacher__person=request.user, is_active=True,
        ).select_related("lesson", "term").first()
        if offering is None:
            raise APIError("offering_not_found", "Active course offering was not found.", 404)

        enrollments = active_enrollments(
            Enrollment.objects.filter(offering=offering)
        ).select_related("student__person")
        student_person_ids = list(enrollments.values_list("student__person_id", flat=True).distinct())
        student_role_names = ROLE_ALIASES["student"]
        accounts = UserAccount.objects.filter(
            person_id__in=student_person_ids, is_active=True, role__is_active=True,
            role__role_name__in=student_role_names,
        ).select_related("person", "role").order_by("person_id", "pk")

        # A person may have multiple active student aliases; send exactly one copy.
        recipient_by_person = {}
        for account in accounts:
            recipient_by_person.setdefault(account.person_id, account)
        recipients = list(recipient_by_person.values())
        if not recipients:
            raise APIError("no_active_student_accounts", "No active student accounts were found for this class.", 409)

        communication_type = Constant.objects.filter(
            category="communication_type", code="official", is_active=True,
        ).first()
        unread_status = Constant.objects.filter(
            category="communication_status", code="unread", is_active=True,
        ).first()

        with transaction.atomic():
            Communication.objects.bulk_create([
                Communication(
                    sender=sender, receiver=recipient, subject=subject.strip(),
                    message_body=message_body.strip(),
                    communication_type=communication_type, status=unread_status,
                )
                for recipient in recipients
            ])

        return JsonResponse({
            "sent_count": len(recipients),
            "offering": {
                "id": offering.pk, "lesson": offering.lesson.title,
                "term_id": offering.term_id,
            },
            "subject": subject.strip(),
        }, status=201)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

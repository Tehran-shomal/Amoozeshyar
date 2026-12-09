"""Session-authenticated JSON API for support tickets."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.core.api import APIError, error_response, read_json
from apps.core.models import Constant, Ticket, TicketCategory


def _auth_error(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    return None


def _ticket_visible_to(user, ticket):
    return user.is_staff or user.is_superuser or ticket.creator_id == user.pk or ticket.assigned_to_id == user.pk


def _category_payload(category):
    return {
        "id": category.pk,
        "name": category.name,
        "parent_id": category.parent_id,
        "is_active": category.is_active,
    }


def _ticket_payload(ticket, include_replies=False):
    payload = {
        "id": ticket.pk,
        "creator": {"id": ticket.creator_id, "full_name": ticket.creator.full_name},
        "category": _category_payload(ticket.category),
        "subject": ticket.subject,
        "content": ticket.content,
        "parent_id": ticket.parent_id,
        "status": ({"code": ticket.status.code, "label": ticket.status.label} if ticket.status_id else None),
        "assigned_to": ({"id": ticket.assigned_to_id, "full_name": ticket.assigned_to.full_name} if ticket.assigned_to_id else None),
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
        "is_closed": ticket.is_closed,
    }
    if include_replies:
        payload["replies"] = [_ticket_payload(reply) for reply in ticket.replies.select_related("creator", "category", "status", "assigned_to").order_by("created_at")]
    return payload


@require_GET
def categories_view(request):
    auth = _auth_error(request)
    if auth:
        return auth
    categories = TicketCategory.objects.filter(is_active=True).select_related("parent").order_by("name")
    return JsonResponse({"categories": [_category_payload(item) for item in categories]})


@require_http_methods(["GET", "POST"])
def tickets_view(request):
    auth = _auth_error(request)
    if auth:
        return auth
    if request.method == "GET":
        queryset = Ticket.objects.select_related("creator", "category", "status", "assigned_to")
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(creator=request.user) | queryset.filter(assigned_to=request.user)
        return JsonResponse({"tickets": [_ticket_payload(item) for item in queryset.distinct().order_by("-created_at")]})

    try:
        data = read_json(request)
        category_id = data.get("category_id")
        subject = data.get("subject")
        content = data.get("content")
        if isinstance(category_id, bool) or not isinstance(category_id, int):
            raise APIError("invalid_category", "category_id must be an integer.")
        if not isinstance(subject, str) or not subject.strip() or len(subject.strip()) > 200:
            raise APIError("invalid_subject", "subject is required and must be at most 200 characters.")
        if not isinstance(content, str) or not content.strip() or len(content.strip()) > 1000:
            raise APIError("invalid_content", "content is required and must be at most 1000 characters.")
        category = get_object_or_404(TicketCategory, pk=category_id, is_active=True)
        ticket = Ticket.objects.create(creator=request.user, category=category, subject=subject.strip(), content=content.strip())
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"ticket": _ticket_payload(ticket)}, status=201)


@require_GET
def ticket_detail_view(request, ticket_id):
    auth = _auth_error(request)
    if auth:
        return auth
    ticket = get_object_or_404(Ticket.objects.select_related("creator", "category", "status", "assigned_to"), pk=ticket_id)
    if not _ticket_visible_to(request.user, ticket):
        return error_response("permission_denied", "You cannot access this ticket.", 403)
    return JsonResponse({"ticket": _ticket_payload(ticket, include_replies=True)})


@require_POST
def ticket_reply_view(request, ticket_id):
    auth = _auth_error(request)
    if auth:
        return auth
    ticket = get_object_or_404(Ticket.objects.select_related("creator", "category", "status", "assigned_to"), pk=ticket_id)
    if not _ticket_visible_to(request.user, ticket):
        return error_response("permission_denied", "You cannot reply to this ticket.", 403)
    if ticket.is_closed:
        return error_response("ticket_closed", "Closed tickets cannot receive replies.", 409)
    try:
        data = read_json(request)
        content = data.get("content")
        if not isinstance(content, str) or not content.strip() or len(content.strip()) > 1000:
            raise APIError("invalid_content", "content is required and must be at most 1000 characters.")
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    reply = Ticket.objects.create(creator=request.user, category=ticket.category, subject=f"Re: {ticket.subject}"[:200], content=content.strip(), parent=ticket)
    return JsonResponse({"reply": _ticket_payload(reply)}, status=201)


@require_POST
def ticket_status_view(request, ticket_id):
    auth = _auth_error(request)
    if auth:
        return auth
    ticket = get_object_or_404(Ticket.objects.select_related("creator", "category", "status", "assigned_to"), pk=ticket_id)
    if not (request.user.is_staff or request.user.is_superuser or ticket.assigned_to_id == request.user.pk):
        return error_response("permission_denied", "Only support staff can change ticket status.", 403)
    try:
        data = read_json(request)
        code = data.get("status_code")
        if not isinstance(code, str) or not code.strip():
            raise APIError("invalid_status", "status_code is required.")
        status = get_object_or_404(Constant, category="ticket_status", code=code.strip(), is_active=True)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    ticket.status = status
    ticket.save(update_fields=["status", "updated_at"])
    return JsonResponse({"ticket": _ticket_payload(ticket)})

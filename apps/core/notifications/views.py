"""Session-authenticated API for a person's own notifications."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.core.api import error_response
from apps.core.models import Notification


def _auth_error(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    return None


def _payload(item):
    return {
        "id": item.pk,
        "title": item.title,
        "message": item.message,
        "type": ({"code": item.notification_type.code, "label": item.notification_type.label} if item.notification_type_id else None),
        "related_exam_id": item.related_exam_id,
        "is_read": item.is_read,
        "sent_at": item.sent_at.isoformat() if item.sent_at else None,
        "created_at": item.created_at.isoformat(),
        "read_at": item.read_at.isoformat() if item.read_at else None,
    }


@require_GET
def notifications_list_view(request):
    auth = _auth_error(request)
    if auth:
        return auth
    queryset = Notification.objects.filter(user__person=request.user).select_related("notification_type", "related_exam").order_by("-created_at")
    unread_count = queryset.filter(is_read=False).count()
    try:
        limit = int(request.GET.get("limit", "50"))
    except (TypeError, ValueError):
        return error_response("invalid_limit", "limit must be an integer.", 400)
    if not 1 <= limit <= 100:
        return error_response("invalid_limit", "limit must be between 1 and 100.", 400)
    return JsonResponse({"unread_count": unread_count, "notifications": [_payload(item) for item in queryset[:limit]]})


@require_POST
def mark_notification_read_view(request, notification_id):
    auth = _auth_error(request)
    if auth:
        return auth
    item = get_object_or_404(Notification.objects.select_related("notification_type", "related_exam"), pk=notification_id, user__person=request.user)
    if not item.is_read:
        item.is_read = True
        item.read_at = timezone.now()
        item.save(update_fields=["is_read", "read_at"])
    return JsonResponse({"notification": _payload(item)})


@require_POST
def mark_all_notifications_read_view(request):
    auth = _auth_error(request)
    if auth:
        return auth
    now = timezone.now()
    updated = Notification.objects.filter(user__person=request.user, is_read=False).update(is_read=True, read_at=now)
    return JsonResponse({"success": True, "updated_count": updated})

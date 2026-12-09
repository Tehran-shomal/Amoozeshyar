"""Administrative role-account assignment API; Person password hashes remain authoritative."""
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.core.accounts.permissions import role_required
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Person, Role, UserAccount
from apps.core.accounts.services import _normalize_role


def _account_payload(account):
    return {
        "id": account.pk,
        "person": {"id": account.person_id, "username": account.person.username, "full_name": account.person.full_name, "email": account.person.email},
        "role": {"id": account.role_id, "name": account.role.role_name, "is_active": account.role.is_active},
        "username": account.username,
        "is_active": account.is_active,
        "failed_login_count": account.failed_login_count,
        "locked_until": account.locked_until,
        "last_login_at": account.last_login_at,
        "last_activity_at": account.last_activity_at,
        "created_at": account.created_at,
    }


def _is_admin_role(role):
    return _normalize_role(role.role_name) == "admin"


def _active_admin_account_count(exclude_pk=None):
    accounts = UserAccount.objects.filter(is_active=True, role__is_active=True).select_related("role")
    if exclude_pk is not None:
        accounts = accounts.exclude(pk=exclude_pk)
    return sum(1 for account in accounts if _is_admin_role(account.role))


@require_GET
@role_required("admin")
def role_accounts_view(request):
    rows = UserAccount.objects.select_related("person", "role").order_by("person__last_name", "person__first_name", "pk")
    person_id = request.GET.get("person_id", "").strip()
    role_id = request.GET.get("role_id", "").strip()
    active = request.GET.get("is_active", "").strip().lower()
    if person_id:
        if not person_id.isdigit():
            return error_response("invalid_person_id", "person_id must be a positive integer.", 400)
        rows = rows.filter(person_id=int(person_id))
    if role_id:
        if not role_id.isdigit():
            return error_response("invalid_role_id", "role_id must be a positive integer.", 400)
        rows = rows.filter(role_id=int(role_id))
    if active in {"true", "1"}:
        rows = rows.filter(is_active=True)
    elif active in {"false", "0"}:
        rows = rows.filter(is_active=False)
    elif active:
        return error_response("invalid_is_active", "is_active must be true or false.", 400)
    return JsonResponse({"count": rows.count(), "results": [_account_payload(row) for row in rows[:500]]})


@require_POST
@role_required("admin")
def create_role_account_view(request):
    try:
        payload = read_json(request)
        allowed_fields = {"person_id", "role_id", "username"}
        if set(payload) - allowed_fields:
            raise APIError("invalid_fields", "Only person_id, role_id and username are accepted.")
        if not payload or not allowed_fields.issubset(payload):
            raise APIError("missing_fields", "person_id, role_id and username are required.")
        person_id, role_id, username = payload.get("person_id"), payload.get("role_id"), payload.get("username")
        if isinstance(person_id, bool) or not str(person_id or "").isdigit() or int(person_id) <= 0:
            raise APIError("invalid_person_id", "person_id must be a positive integer.")
        if isinstance(role_id, bool) or not str(role_id or "").isdigit() or int(role_id) <= 0:
            raise APIError("invalid_role_id", "role_id must be a positive integer.")
        if not isinstance(username, str) or not username.strip() or len(username.strip()) > 150:
            raise APIError("invalid_username", "username is required and must be at most 150 characters.")
        username = username.strip()
        with transaction.atomic():
            person = get_object_or_404(Person.objects.select_for_update(), pk=int(person_id))
            role = get_object_or_404(Role.objects.select_for_update(), pk=int(role_id), is_active=True)
            if _is_admin_role(role) and not request.user.is_superuser:
                raise APIError("superuser_required", "Only a superuser can assign an administrator role.", 403)
            if Person.objects.filter(username=username).exists() or UserAccount.objects.filter(username=username).exists():
                raise APIError("username_unavailable", "This username is already in use.", 409)
            if UserAccount.objects.filter(person=person, role=role).exists():
                raise APIError("role_account_exists", "This person already has an account for this role.", 409)
            account = UserAccount.objects.create(person=person, role=role, username=username, password="!")
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    except IntegrityError:
        return error_response("account_conflict", "The role account conflicts with an existing record.", 409)
    return JsonResponse({"account": _account_payload(account)}, status=201)


@require_http_methods(["PATCH"])
@role_required("admin")
def update_role_account_view(request, account_id):
    try:
        payload = read_json(request)
        allowed = {"is_active", "role_id"}
        if not payload or set(payload) - allowed:
            raise APIError("invalid_fields", "Only is_active and role_id may be updated.")
        with transaction.atomic():
            account = get_object_or_404(UserAccount.objects.select_for_update().select_related("person", "role"), pk=account_id)
            current_is_admin = _is_admin_role(account.role)
            target_role = account.role
            if "role_id" in payload:
                role_id = payload["role_id"]
                if isinstance(role_id, bool) or not str(role_id).isdigit() or int(role_id) <= 0:
                    raise APIError("invalid_role_id", "role_id must be a positive integer.")
                target_role = get_object_or_404(Role.objects.select_for_update(), pk=int(role_id), is_active=True)
                if _is_admin_role(target_role) and not request.user.is_superuser:
                    raise APIError("superuser_required", "Only a superuser can assign an administrator role.", 403)
            target_active = payload.get("is_active", account.is_active)
            if not isinstance(target_active, bool):
                raise APIError("invalid_is_active", "is_active must be a boolean.")
            if current_is_admin and (not target_active or not _is_admin_role(target_role)):
                if not request.user.is_superuser:
                    raise APIError("superuser_required", "Only a superuser can change an administrator account.", 403)
                if account.is_active and account.role.is_active and _active_admin_account_count(exclude_pk=account.pk) == 0:
                    raise APIError("last_admin_account", "The last active administrator account cannot be disabled or demoted.", 409)
            if "is_active" in payload:
                account.is_active = payload["is_active"]
            if "role_id" in payload:
                if UserAccount.objects.filter(person=account.person, role=target_role).exclude(pk=account.pk).exists():
                    raise APIError("role_account_exists", "This person already has an account for this role.", 409)
                account.role = target_role
            account.save(update_fields=["is_active", "role"])
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"account": _account_payload(account)})

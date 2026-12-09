import base64
import io
import secrets
import time
from datetime import timedelta

import qrcode
import qrcode.image.svg

from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import OperationalError
from django.utils import timezone
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from apps.core.api import APIError, error_response, read_json
from apps.core.accounts.audit import record_security_event
from apps.core.accounts.services import (
    authenticate_person,
    role_codes_for,
    store_authenticated_account,
)
from apps.core.accounts.mfa import authenticator_uri
from apps.core.accounts.mfa_services import (
    consume_mfa_code, start_mfa_enrollment, confirm_mfa_enrollment, disable_mfa,
)
from apps.core.models import PersonMFADevice, Person, SecurityAuditEvent

MFA_CHALLENGE_SESSION_KEY = "mfa_login_challenge"
MFA_CHALLENGE_TTL_SECONDS = 300
MFA_MAX_ATTEMPTS = 5
MFA_RATE_WINDOW = timedelta(minutes=15)
MFA_MAX_FAILURES_PER_PERSON = 10
MFA_MAX_FAILURES_PER_IP = 30


def _mfa_login_rate_limited(request, person):
    """Apply a cross-session MFA failure budget using durable audit records."""
    since = timezone.now() - MFA_RATE_WINDOW
    failures = SecurityAuditEvent.objects.filter(
        event_type="mfa_login_failed", occurred_at__gte=since,
    )
    if failures.filter(actor=person).count() >= MFA_MAX_FAILURES_PER_PERSON:
        return True
    remote_addr = request.META.get("REMOTE_ADDR")
    if remote_addr and failures.filter(ip_address=remote_addr).count() >= MFA_MAX_FAILURES_PER_IP:
        return True
    return False


@require_GET
@ensure_csrf_cookie
def csrf_token_view(request):
    """Set the CSRF cookie and return a token for browser JSON requests."""
    return JsonResponse({"csrf_token": get_token(request)})


def _user_payload(user):
    return {
        "id": user.pk,
        "username": user.get_username(),
        "full_name": user.full_name,
        "roles": sorted(role_codes_for(user)),
    }


def _start_mfa_challenge(request, user, remember_me):
    account_id = getattr(request, "_authenticated_user_account_id", None)
    request.session.cycle_key()
    request.session[MFA_CHALLENGE_SESSION_KEY] = {
        "token": secrets.token_urlsafe(32),
        "person_id": user.pk,
        "account_id": account_id,
        "remember_me": remember_me,
        "created_at": int(time.time()),
        "attempts": 0,
    }
    request.session.set_expiry(MFA_CHALLENGE_TTL_SECONDS)


def _complete_mfa_login(request, challenge, person):
    request._authenticated_user_account_id = challenge.get("account_id")
    auth_login(request, person)
    store_authenticated_account(request)
    request.session.set_expiry(None if challenge.get("remember_me", True) else 0)
    request.session.pop(MFA_CHALLENGE_SESSION_KEY, None)
    record_security_event("login_succeeded", request=request, actor=person, success=True,
                          metadata={"mfa": True})


@require_POST
def login_view(request):
    try:
        payload = read_json(request)
        username = payload.get("username")
        password = payload.get("password")
        remember_me = payload.get("remember_me", True)
        if not isinstance(username, str) or not username.strip():
            raise APIError("missing_credentials", "A username is required.")
        if not isinstance(password, str) or not password:
            raise APIError("missing_credentials", "A password is required.")
        if not isinstance(remember_me, bool):
            raise APIError("invalid_remember_preference", "remember_me must be a boolean.")

        user = authenticate_person(username.strip(), password, request=request, defer_success_audit=True)
        if user is None:
            return error_response("invalid_credentials", "Username or password is incorrect.", 401)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    except OperationalError:
        return error_response("database_unavailable", "ساختار دیتابیس برای ورود آماده نیست.", 503)

    if PersonMFADevice.objects.filter(person=user, is_enabled=True).exists():
        _start_mfa_challenge(request, user, remember_me)
        return JsonResponse({"mfa_required": True, "message": "Authenticator verification is required."}, status=202)

    auth_login(request, user)
    store_authenticated_account(request)
    request.session.set_expiry(None if remember_me else 0)
    record_security_event("login_succeeded", request=request, actor=user, success=True)
    return JsonResponse({"user": _user_payload(user)})


@require_POST
def verify_mfa_login_view(request):
    try:
        payload = read_json(request)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)

    challenge = request.session.get(MFA_CHALLENGE_SESSION_KEY)
    if not challenge:
        return error_response("mfa_challenge_expired", "The MFA challenge is missing or expired.", 401)
    age = int(time.time()) - int(challenge.get("created_at", 0))
    if age < 0 or age > MFA_CHALLENGE_TTL_SECONDS or challenge.get("attempts", 0) >= MFA_MAX_ATTEMPTS:
        request.session.pop(MFA_CHALLENGE_SESSION_KEY, None)
        return error_response("mfa_challenge_expired", "The MFA challenge has expired.", 401)

    code = payload.get("code")
    if not isinstance(code, str) or not code.strip() or len(code) > 32:
        return error_response("invalid_mfa_code", "Enter a valid authenticator or recovery code.", 400)

    person = Person.objects.filter(pk=challenge.get("person_id"), is_active=True).first()
    if person is None:
        request.session.pop(MFA_CHALLENGE_SESSION_KEY, None)
        return error_response("mfa_challenge_expired", "The MFA challenge has expired.", 401)

    try:
        if _mfa_login_rate_limited(request, person):
            request.session.pop(MFA_CHALLENGE_SESSION_KEY, None)
            return error_response("mfa_rate_limited", "Too many verification failures. Try again later.", 429)
        accepted = consume_mfa_code(person, code.strip())
    except (ValueError, ImproperlyConfigured):
        accepted = False
    except OperationalError:
        return error_response("database_unavailable", "MFA verification is temporarily unavailable.", 503)
    if not accepted:
        challenge["attempts"] = int(challenge.get("attempts", 0)) + 1
        if challenge["attempts"] >= MFA_MAX_ATTEMPTS:
            request.session.pop(MFA_CHALLENGE_SESSION_KEY, None)
        else:
            request.session[MFA_CHALLENGE_SESSION_KEY] = challenge
        record_security_event("mfa_login_failed", request=request, actor=person, success=False,
                              metadata={"attempt": challenge["attempts"]})
        return error_response("invalid_mfa_code", "The authenticator code is incorrect or expired.", 401)

    _complete_mfa_login(request, challenge, person)
    return JsonResponse({"user": _user_payload(person)})



@require_GET
def mfa_status_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        device = PersonMFADevice.objects.filter(person=request.user).first()
    except OperationalError:
        return error_response("database_unavailable", "MFA status is temporarily unavailable.", 503)
    return JsonResponse({
        "enabled": bool(device and device.is_enabled),
        "enrollment_pending": bool(device and not device.is_enabled),
        "recovery_codes_available": bool(device and device.is_enabled),
    })


def _mfa_qr_data_uri(otpauth_uri):
    """Render an enrollment QR locally; never send the secret to a third party."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=4,
    )
    qr.add_data(otpauth_uri)
    qr.make(fit=True)
    image = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buffer = io.BytesIO()
    image.save(buffer)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


@require_POST
def mfa_enrollment_start_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        payload = read_json(request)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    password = payload.get("password")
    if not isinstance(password, str) or not check_password(password, request.user.password):
        record_security_event("mfa_enrollment_reauth_failed", request=request, actor=request.user, success=False)
        return error_response("invalid_credentials", "Password verification failed.", 401)
    try:
        _device, secret = start_mfa_enrollment(request.user)
        uri = authenticator_uri(secret, request.user.username)
        qr_code_data_uri = _mfa_qr_data_uri(uri)
    except ValidationError as error:
        return error_response("mfa_enrollment_unavailable", str(error), 409)
    except (ImproperlyConfigured, OperationalError):
        return error_response("mfa_configuration_error", "MFA is not configured or temporarily unavailable.", 503)
    record_security_event("mfa_enrollment_started", request=request, actor=request.user, success=True)
    response = JsonResponse({"secret": secret, "otpauth_uri": uri, "qr_code_data_uri": qr_code_data_uri, "issuer": "Amoozeshyar"})
    response["Cache-Control"] = "no-store, max-age=0"
    response["Pragma"] = "no-cache"
    return response


@require_POST
def mfa_enrollment_confirm_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        payload = read_json(request)
        code = payload.get("code")
        if not isinstance(code, str):
            raise APIError("invalid_mfa_code", "A valid authenticator code is required.", 400)
        recovery_codes = confirm_mfa_enrollment(request.user, code)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    except ValidationError:
        record_security_event("mfa_enrollment_failed", request=request, actor=request.user, success=False)
        return error_response("invalid_mfa_code", "The authenticator code is invalid or expired.", 400)
    except (ImproperlyConfigured, OperationalError):
        return error_response("mfa_configuration_error", "MFA is not configured or temporarily unavailable.", 503)
    record_security_event("mfa_enrollment_completed", request=request, actor=request.user, success=True)
    response = JsonResponse({
        "enabled": True,
        "recovery_codes": recovery_codes,
        "warning": "Recovery codes are shown once. Store them securely; they cannot be displayed again.",
    })
    response["Cache-Control"] = "no-store, max-age=0"
    response["Pragma"] = "no-cache"
    return response


@require_POST
def mfa_disable_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    now = int(time.time())
    locked_until = int(request.session.get("mfa_disable_locked_until", 0))
    if locked_until > now:
        return error_response("mfa_disable_locked", "Too many attempts. Try again later.", 423)
    try:
        payload = read_json(request)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    password = payload.get("password")
    if not isinstance(password, str) or not check_password(password, request.user.password):
        attempts = int(request.session.get("mfa_disable_attempts", 0)) + 1
        request.session["mfa_disable_attempts"] = attempts
        if attempts >= 5:
            request.session["mfa_disable_locked_until"] = now + 900
            request.session["mfa_disable_attempts"] = 0
        record_security_event("mfa_disable_failed", request=request, actor=request.user, success=False)
        return error_response("invalid_credentials", "Password verification failed.", 401)
    try:
        existed = disable_mfa(request.user)
    except OperationalError:
        return error_response("database_unavailable", "MFA settings are temporarily unavailable.", 503)
    request.session.pop("mfa_disable_attempts", None)
    request.session.pop("mfa_disable_locked_until", None)
    record_security_event("mfa_disabled", request=request, actor=request.user, success=True)
    return JsonResponse({"disabled": bool(existed)})

@require_POST
def logout_view(request):
    if not request.user.is_authenticated:
        return error_response(
            "authentication_required",
            "Authentication is required.",
            401,
        )
    record_security_event(
        "logout_succeeded",
        request=request,
        actor=request.user,
        success=True,
    )
    auth_logout(request)
    return JsonResponse({"success": True})


@require_GET
def me_view(request):
    if not request.user.is_authenticated:
        return error_response(
            "authentication_required",
            "Authentication is required.",
            401,
        )
    return JsonResponse({"user": _user_payload(request.user)})

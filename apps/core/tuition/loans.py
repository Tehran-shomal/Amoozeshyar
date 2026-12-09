"""Student loan applications and dual student-affairs/finance approval."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.core.accounts.services import (
    USER_ACCOUNT_SESSION_KEY,
    _normalize_role,
    current_student,
    current_user_account,
)
from apps.core.api import APIError, error_response, read_json
from apps.core.models import Installment, LoanRequest, Term, UserAccount


def _student_for_request(request):
    if not request.user.is_authenticated:
        return None, error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user), None
    except APIError as exc:
        return None, error_response(exc.code, exc.message, exc.status_code)


def _reviewer_for_request(request):
    account = current_user_account(request)
    if account is not None:
        return account
    if request.session.get(USER_ACCOUNT_SESSION_KEY) is not None:
        return None
    accounts = list(
        UserAccount.objects.select_related("role", "person").filter(
            person=request.user, is_active=True, role__is_active=True,
        ).order_by("pk")[:2]
    )
    return accounts[0] if len(accounts) == 1 else None


def _loan_payload(item, include_installments=True):
    data = {
        "id": item.pk,
        "student_code": item.student.student_code,
        "term_id": item.term_id,
        "amount": str(item.amount),
        "installment_count": item.installment_count,
        "reason": item.reason,
        "status": item.status,
        "student_affairs_reviewed_at": item.student_affairs_reviewed_at.isoformat() if item.student_affairs_reviewed_at else None,
        "student_affairs_note": item.student_affairs_note,
        "finance_reviewed_at": item.finance_reviewed_at.isoformat() if item.finance_reviewed_at else None,
        "finance_note": item.finance_note,
        "created_at": item.created_at.isoformat(),
    }
    if include_installments:
        data["installments"] = [
            {
                "id": row.pk,
                "number": row.installment_number,
                "amount": str(row.amount),
                "due_date": row.due_date.isoformat(),
                "status": row.status,
                "payment_id": row.payment_id,
                "paid_at": row.paid_at.isoformat() if row.paid_at else None,
            }
            for row in item.installments.all()
        ]
    return data


def _parse_money(raw, field_name):
    if isinstance(raw, bool) or raw is None:
        raise APIError("invalid_amount", f"{field_name} must be a positive decimal amount.")
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise APIError("invalid_amount", f"{field_name} must be a valid decimal amount.")
    if (
        not amount.is_finite()
        or amount <= 0
        or amount.as_tuple().exponent < -2
        or amount >= Decimal("10000000000000000")
    ):
        raise APIError("invalid_amount", f"{field_name} must be positive, fit DECIMAL(18,2), and have at most two decimal places.")
    return amount


def _parse_schedule(raw_rows, loan):
    if not isinstance(raw_rows, list) or len(raw_rows) != loan.installment_count:
        raise APIError("invalid_installment_schedule", "The schedule must contain exactly installment_count entries.")
    parsed = []
    previous_date = None
    total = Decimal("0.00")
    for index, row in enumerate(raw_rows, start=1):
        if not isinstance(row, dict):
            raise APIError("invalid_installment_schedule", "Each installment must be an object.")
        try:
            due_date = date.fromisoformat(row.get("due_date", ""))
        except (TypeError, ValueError):
            raise APIError("invalid_installment_date", "Each due_date must be an ISO date (YYYY-MM-DD).")
        if previous_date is not None and due_date <= previous_date:
            raise APIError("invalid_installment_dates", "Installment due dates must be strictly increasing.")
        amount = _parse_money(row.get("amount"), f"installments[{index - 1}].amount")
        parsed.append({"installment_number": index, "due_date": due_date, "amount": amount})
        previous_date = due_date
        total += amount
    if total != loan.amount:
        raise APIError("installment_total_mismatch", "The sum of installment amounts must equal the approved loan amount.")
    return parsed


@require_http_methods(["GET", "POST"])
def loans_view(request):
    student, denied = _student_for_request(request)
    if denied:
        return denied
    if request.method == "GET":
        items = LoanRequest.objects.filter(student=student).select_related("student", "term").prefetch_related("installments")
        return JsonResponse({"loans": [_loan_payload(item) for item in items]})
    try:
        payload = read_json(request)
        amount = _parse_money(payload.get("amount"), "amount")
        raw_count = payload.get("installment_count")
        if isinstance(raw_count, bool) or not isinstance(raw_count, int) or raw_count <= 0:
            raise APIError("invalid_installment_count", "installment_count must be a positive integer.")
        reason = payload.get("reason", "")
        if not isinstance(reason, str) or len(reason.strip()) > 3000:
            raise APIError("invalid_reason", "reason must be a string of at most 3000 characters.")
        term = None
        term_id = payload.get("term_id")
        if term_id is not None:
            if isinstance(term_id, bool) or not str(term_id).isdigit() or int(term_id) <= 0:
                raise APIError("invalid_term", "term_id must be a valid positive integer.")
            term = Term.objects.filter(pk=int(term_id)).first()
            if term is None:
                raise APIError("term_not_found", "The requested term was not found.", 404)
        item = LoanRequest.objects.create(
            student=student, term=term, amount=amount,
            installment_count=raw_count, reason=reason.strip(),
        )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    item = LoanRequest.objects.select_related("student", "term").prefetch_related("installments").get(pk=item.pk)
    return JsonResponse({"loan": _loan_payload(item)}, status=201)


@require_GET
def loan_detail_view(request, loan_id):
    student, denied = _student_for_request(request)
    if denied:
        return denied
    item = LoanRequest.objects.filter(pk=loan_id, student=student).select_related("student", "term").prefetch_related("installments").first()
    if item is None:
        return error_response("loan_not_found", "Loan request not found.", 404)
    return JsonResponse({"loan": _loan_payload(item)})


@require_GET
def loan_review_queue_view(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    account = _reviewer_for_request(request)
    if account is None:
        return error_response("permission_denied", "An active reviewer account is required.", 403)
    role = _normalize_role(account.role.role_name)
    if role == "student_affairs_officer":
        statuses = [LoanRequest.Status.PENDING_STUDENT_AFFAIRS]
    elif role == "finance_officer":
        statuses = [LoanRequest.Status.PENDING_FINANCE]
    elif role == "admin":
        statuses = [LoanRequest.Status.PENDING_STUDENT_AFFAIRS, LoanRequest.Status.PENDING_FINANCE]
    else:
        return error_response("permission_denied", "This role cannot review loan requests.", 403)
    items = (
        LoanRequest.objects.filter(status__in=statuses)
        .select_related("student", "term")
        .prefetch_related("installments")
    )
    return JsonResponse({"loans": [_loan_payload(item) for item in items]})


@require_POST
def review_loan_view(request, loan_id):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    account = _reviewer_for_request(request)
    if account is None:
        return error_response("permission_denied", "An active reviewer account is required.", 403)
    role = _normalize_role(account.role.role_name)
    try:
        payload = read_json(request)
        decision = payload.get("decision")
        if decision not in {"approved", "rejected"}:
            raise APIError("invalid_decision", "decision must be approved or rejected.")
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 3000:
            raise APIError("invalid_note", "note must be a string of at most 3000 characters.")
        with transaction.atomic():
            item = LoanRequest.objects.select_for_update().filter(pk=loan_id).first()
            if item is None:
                raise APIError("loan_not_found", "Loan request not found.", 404)
            if item.status == LoanRequest.Status.PENDING_STUDENT_AFFAIRS:
                if role not in {"student_affairs_officer", "admin"}:
                    raise APIError("permission_denied", "Only student affairs may review this stage.", 403)
                item.student_affairs_reviewer = account
                item.student_affairs_reviewed_at = timezone.now()
                item.student_affairs_note = note.strip()
                item.status = (
                    LoanRequest.Status.PENDING_FINANCE if decision == "approved"
                    else LoanRequest.Status.REJECTED
                )
                item.save(update_fields=[
                    "student_affairs_reviewer", "student_affairs_reviewed_at",
                    "student_affairs_note", "status", "updated_at",
                ])
            elif item.status == LoanRequest.Status.PENDING_FINANCE:
                if role not in {"finance_officer", "admin"}:
                    raise APIError("permission_denied", "Only finance may review this stage.", 403)
                if (
                    item.student_affairs_reviewer_id
                    and item.student_affairs_reviewer.person_id == account.person_id
                ):
                    raise APIError("separation_of_duties", "The same person cannot approve both review stages.", 403)
                schedule = _parse_schedule(payload.get("installments"), item) if decision == "approved" else []
                item.finance_reviewer = account
                item.finance_reviewed_at = timezone.now()
                item.finance_note = note.strip()
                item.status = LoanRequest.Status.APPROVED if decision == "approved" else LoanRequest.Status.REJECTED
                item.save(update_fields=[
                    "finance_reviewer", "finance_reviewed_at", "finance_note", "status", "updated_at",
                ])
                if schedule:
                    Installment.objects.bulk_create([
                        Installment(loan_request=item, **row) for row in schedule
                    ])
            else:
                raise APIError("loan_already_finalized", "This loan request has already reached a final state.", 409)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    item = LoanRequest.objects.select_related("student", "term").prefetch_related("installments").get(pk=item.pk)
    return JsonResponse({"loan": _loan_payload(item)})

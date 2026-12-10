"""Student-scoped tuition, payment history, receipts and refund requests."""
from decimal import Decimal, InvalidOperation
import csv

from django.conf import settings

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.core.accounts.audit import record_security_event
from apps.core.accounts.permissions import account_role_required
from apps.core.accounts.services import _normalize_role, current_student, current_user_account
from apps.core.api import APIError, error_response, read_json
from apps.core.enrollment.services import active_enrollments
from apps.core.models import (
    Constant,
    Enrollment,
    FinancialLedgerEntry,
    Field,
    CourseOffering,
    Payment,
    RefundRequest,
    Student,
    Term,
    TuitionFeeSchedule,
    TuitionReceipt,
)
from apps.core.tuition.calculations import TuitionRateNotConfigured, calculate_course_tuition
from apps.core.tuition.ledger import get_student_ledger_net_due
from apps.core.tuition.loans import _reviewer_for_request


def _authenticated(request):
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    try:
        return current_student(request.user)
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)


def _payment_data(payment):
    return {
        "id": payment.pk,
        "term_id": payment.term_id,
        "amount": str(payment.amount),
        "payment_date": payment.payment_date.isoformat(),
        "tracking_code": payment.tracking_code,
        "status": ({"code": payment.status.code, "label": payment.status.label} if payment.status_id else None),
    }


def _refund_data(item):
    return {
        "id": item.pk,
        "payment_id": item.refund_payment_link_id,
        "tracking_code": item.refund_payment_link.tracking_code,
        "amount": str(item.refund_value_requested),
        "reason": item.refund_justification_text,
        "status": ({"code": item.refund_review_state.code, "label": item.refund_review_state.label} if item.refund_review_state_id else None),
    }


def _fee_schedule_data(schedule):
    return {
        "id": schedule.pk,
        "term_id": schedule.term_id,
        "term_code": schedule.term.term_code,
        "educational_level_id": schedule.educational_level_id,
        "educational_level": schedule.educational_level.label,
        "field_id": schedule.field_id,
        "field_name": getattr(schedule.field, "name", "") or getattr(schedule.field, "field_name", ""),
        "lesson_type_id": schedule.lesson_type_id,
        "lesson_type": schedule.lesson_type.label,
        "theory_unit_rate": str(schedule.theory_unit_rate) if schedule.theory_unit_rate is not None else None,
        "practical_unit_rate": str(schedule.practical_unit_rate) if schedule.practical_unit_rate is not None else None,
        "currency": schedule.currency_code,
        "is_configured": schedule.is_configured,
        "is_active": schedule.is_active,
        "approved_by_id": schedule.approved_by_id,
        "approved_at": schedule.approved_at.isoformat() if schedule.approved_at else None,
        "notes": schedule.notes,
        "created_at": schedule.created_at.isoformat() if schedule.created_at else None,
        "updated_at": schedule.updated_at.isoformat() if schedule.updated_at else None,
    }


def _positive_id(value, field_name):
    if isinstance(value, bool):
        raise APIError("invalid_field", f"{field_name} must be a positive integer.")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise APIError("invalid_field", f"{field_name} must be a positive integer.")
    if result <= 0 or str(result) != str(value).strip():
        raise APIError("invalid_field", f"{field_name} must be a positive integer.")
    return result


def _nonnegative_rate(value, field_name):
    if isinstance(value, bool):
        raise APIError("invalid_rate", f"{field_name} must be a non-negative decimal.")
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise APIError("invalid_rate", f"{field_name} must be a non-negative decimal.")
    if not rate.is_finite() or rate < 0:
        raise APIError("invalid_rate", f"{field_name} must be a non-negative decimal.")
    if rate.as_tuple().exponent < -2:
        raise APIError("invalid_rate", f"{field_name} supports at most two decimal places.")
    return rate.quantize(Decimal("0.01"))


@require_http_methods(["GET", "POST"])
@account_role_required("finance_officer", "admin")
def fee_schedules_view(request):
    if request.method == "GET":
        schedules = TuitionFeeSchedule.objects.select_related(
            "term", "educational_level", "field", "lesson_type", "approved_by"
        ).order_by("-term__start_date", "-pk")
        return JsonResponse({"fee_schedules": [_fee_schedule_data(row) for row in schedules]})

    try:
        payload = read_json(request)
        required = {
            "term_id", "educational_level_id", "field_id", "lesson_type_id",
            "theory_unit_rate", "practical_unit_rate",
        }
        allowed = required | {"notes"}
        if not required.issubset(payload) or set(payload) - allowed:
            raise APIError("invalid_fields", "Required fields: term_id, educational_level_id, field_id, lesson_type_id, theory_unit_rate and practical_unit_rate.")
        term = Term.objects.filter(pk=_positive_id(payload["term_id"], "term_id")).first()
        level = Constant.objects.filter(
            pk=_positive_id(payload["educational_level_id"], "educational_level_id"),
            category="educational_level",
        ).first()
        field = Field.objects.filter(pk=_positive_id(payload["field_id"], "field_id")).first()
        lesson_type = Constant.objects.filter(
            pk=_positive_id(payload["lesson_type_id"], "lesson_type_id"),
            category="lesson_type",
        ).first()
        if not all((term, level, field, lesson_type)):
            raise APIError("invalid_scope", "The selected term, educational level, field or lesson type does not exist.", 400)
        notes = payload.get("notes", "")
        if not isinstance(notes, str) or len(notes) > 2000:
            raise APIError("invalid_notes", "Notes must be a string of at most 2000 characters.")
        schedule = TuitionFeeSchedule(
            term=term,
            educational_level=level,
            field=field,
            lesson_type=lesson_type,
            theory_unit_rate=_nonnegative_rate(payload["theory_unit_rate"], "theory_unit_rate"),
            practical_unit_rate=_nonnegative_rate(payload["practical_unit_rate"], "practical_unit_rate"),
            is_active=False,
            notes=notes.strip(),
        )
        schedule.full_clean()
        schedule.save()
        account = current_user_account(request)
        record_security_event(
            "tuition_fee_schedule_created",
            request=request,
            actor=request.user,
            account=account,
            success=True,
            metadata={
                "schedule_id": schedule.pk,
                "term_id": schedule.term_id,
                "educational_level_id": schedule.educational_level_id,
                "field_id": schedule.field_id,
                "lesson_type_id": schedule.lesson_type_id,
            },
        )
        return JsonResponse({
            "message": "Draft tuition fee schedule created; it is not active until approved.",
            "fee_schedule": _fee_schedule_data(schedule),
        }, status=201)
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    except ValidationError as error:
        return error_response("fee_schedule_validation_error", str(error), 400)
    except IntegrityError:
        return error_response("fee_schedule_conflict", "A conflicting fee schedule already exists.", 409)


@require_POST
@account_role_required("finance_officer", "admin")
def approve_fee_schedule_view(request, schedule_id):
    try:
        account = current_user_account(request)
        with transaction.atomic():
            schedule = (
                TuitionFeeSchedule.objects.select_for_update().select_related(
                    "term", "educational_level", "field", "lesson_type"
                )
                .filter(pk=schedule_id)
                .first()
            )
            if schedule is None:
                raise APIError("fee_schedule_not_found", "Fee schedule was not found.", 404)
            if schedule.approved_at or schedule.approved_by_id:
                raise APIError("fee_schedule_immutable", "An approved schedule cannot be approved or edited again.", 409)
            if schedule.theory_unit_rate is None or schedule.practical_unit_rate is None:
                raise APIError("fee_schedule_rates_required", "Both theory and practical unit rates are required before approval.", 400)
            previous_active = TuitionFeeSchedule.objects.select_for_update().filter(
                term_id=schedule.term_id,
                educational_level_id=schedule.educational_level_id,
                field_id=schedule.field_id,
                lesson_type_id=schedule.lesson_type_id,
                is_active=True,
            ).exclude(pk=schedule.pk)
            for previous in previous_active:
                previous.is_active = False
                previous.save(update_fields=["is_active", "updated_at"])
            schedule.approved_by = account
            schedule.approved_at = timezone.now()
            schedule.is_active = True
            schedule.full_clean()
            schedule.save()
        record_security_event(
            "tuition_fee_schedule_approved",
            request=request,
            actor=request.user,
            account=account,
            success=True,
            metadata={
                "schedule_id": schedule.pk,
                "term_id": schedule.term_id,
                "educational_level_id": schedule.educational_level_id,
                "field_id": schedule.field_id,
                "lesson_type_id": schedule.lesson_type_id,
            },
        )
        return JsonResponse({
            "message": "Tuition fee schedule approved and activated.",
            "fee_schedule": _fee_schedule_data(schedule),
        })
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    except ValidationError as error:
        return error_response("fee_schedule_validation_error", str(error), 400)
    except IntegrityError:
        return error_response("fee_schedule_conflict", "Another active schedule exists for this scope.", 409)


@require_POST
@account_role_required("finance_officer", "admin")
def deactivate_fee_schedule_view(request, schedule_id):
    try:
        account = current_user_account(request)
        with transaction.atomic():
            schedule = (
                TuitionFeeSchedule.objects.select_for_update().select_related(
                    "term", "educational_level", "field", "lesson_type"
                )
                .filter(pk=schedule_id)
                .first()
            )
            if schedule is None:
                raise APIError("fee_schedule_not_found", "Fee schedule was not found.", 404)
            if schedule.is_active:
                schedule.is_active = False
                schedule.save(update_fields=["is_active", "updated_at"])
        record_security_event(
            "tuition_fee_schedule_deactivated",
            request=request,
            actor=request.user,
            account=account,
            success=True,
            metadata={"schedule_id": schedule.pk, "term_id": schedule.term_id},
        )
        return JsonResponse({
            "message": "Tuition fee schedule deactivated.",
            "fee_schedule": _fee_schedule_data(schedule),
        })
    except APIError as error:
        return error_response(error.code, error.message, error.status_code)
    except ValidationError as error:
        return error_response("fee_schedule_validation_error", str(error), 400)


@require_GET
@account_role_required("student")
def enrollment_tuition_quote_view(request):
    """Read-only aggregate quote for the signed-in student's active enrollments."""
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student

    enrollments = active_enrollments(
        Enrollment.objects.filter(student=student)
    ).select_related(
        "offering__term", "offering__lesson", "status"
    ).order_by("offering__term__term_code", "offering__lesson__lesson_code", "pk")

    term_code = request.GET.get("term", "").strip()[:40]
    if term_code:
        enrollments = enrollments.filter(offering__term__term_code=term_code)

    items = []
    totals = {}
    for enrollment in enrollments:
        offering = enrollment.offering
        term_key = offering.term_id
        term_bucket = totals.setdefault(term_key, {
            "term_code": offering.term.term_code,
            "total": Decimal("0.00"),
            "complete": True,
            "course_count": 0,
        })
        term_bucket["course_count"] += 1
        item = {
            "enrollment_id": enrollment.pk,
            "offering_id": offering.pk,
            "term_code": offering.term.term_code,
            "lesson_code": offering.lesson.lesson_code,
            "lesson_title": offering.lesson.title,
            "status": "ready",
            "quote": None,
            "error_code": None,
        }
        try:
            quote = calculate_course_tuition(student, offering.term, offering.lesson)
        except TuitionRateNotConfigured:
            item["status"] = "rates_unavailable"
            item["error_code"] = "tuition_rate_not_configured"
            term_bucket["complete"] = False
        else:
            item["quote"] = quote
            term_bucket["total"] += Decimal(quote["total"])
        items.append(item)

    term_totals = []
    for bucket in totals.values():
        term_totals.append({
            "term_code": bucket["term_code"],
            "course_count": bucket["course_count"],
            "status": "ready" if bucket["complete"] else "rates_unavailable",
            "total": str(bucket["total"]) if bucket["complete"] else None,
            "currency": "IRR",
        })

    all_ready = bool(items) and all(item["status"] == "ready" for item in items)
    return JsonResponse({
        "status": "ready" if all_ready else ("rates_unavailable" if items else "empty"),
        "count": len(items),
        "enrollments": items,
        "totals_by_term": term_totals,
        "is_invoice": False,
        "posted_to_ledger": False,
        "notice": "This is an estimate based only on approved active fee schedules; it is not an invoice or a ledger posting.",
    })


@require_GET
@account_role_required("student")
def course_quote_view(request, offering_id):
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    enrollment_scope = active_enrollments(
        Enrollment.objects.filter(student=student, offering_id=offering_id)
    )
    offering = CourseOffering.objects.select_related("term", "lesson").filter(
        pk=offering_id, pk__in=enrollment_scope.values("offering_id")
    ).first()
    if offering is None:
        return error_response("offering_not_found", "An active enrollment for this course was not found.", 404)
    try:
        quote = calculate_course_tuition(student, offering.term, offering.lesson)
    except TuitionRateNotConfigured as error:
        return error_response("tuition_rate_not_configured", str(error), 409)
    return JsonResponse({"quote": quote})


@require_GET
@account_role_required("finance_officer", "admin")
def management_payments_view(request):
    """Searchable, paginated and role-protected transaction register."""
    payments = Payment.objects.select_related("term", "status", "student").order_by("-payment_date", "-pk")
    query = request.GET.get("q", "").strip()[:100]
    status_code = request.GET.get("status", "").strip()[:40]
    term_code = request.GET.get("term", "").strip()[:40]
    if query:
        payments = payments.filter(
            Q(tracking_code__icontains=query) | Q(student__student_code__icontains=query)
            | Q(term__term_code__icontains=query)
        )
    if status_code:
        payments = payments.filter(status__code=status_code)
    if term_code:
        payments = payments.filter(term__term_code=term_code)
    total = payments.count()
    try:
        page_number = max(1, int(request.GET.get("page", "1")))
        page_size = min(100, max(10, int(request.GET.get("page_size", "50"))))
    except (TypeError, ValueError):
        page_number, page_size = 1, 50
    page = Paginator(payments, page_size).get_page(page_number)
    statuses = list(Constant.objects.filter(category="payment_status", is_active=True).order_by("label").values("code", "label"))
    terms = list(Term.objects.filter(payments__isnull=False).distinct().order_by("-term_code").values("term_code"))
    return JsonResponse({"payments": [{
        "id": row.pk,
        "student_code": row.student.student_code,
        "term_code": row.term.term_code,
        "tracking_code": row.tracking_code,
        "amount": str(row.amount),
        "payment_date": row.payment_date.isoformat(),
        "status": row.status.label if row.status_id else "نامشخص",
        "status_code": row.status.code if row.status_id else "unknown",
    } for row in page.object_list], "total": total, "page": page.number,
        "page_size": page_size, "pages": page.paginator.num_pages,
        "has_previous": page.has_previous(), "has_next": page.has_next(),
        "filters": {"statuses": statuses, "terms": terms}})


@require_GET
@account_role_required("finance_officer", "admin")
def management_payment_detail_view(request, payment_id):
    """Return safe transaction details; no bank credentials or card data exist here."""
    payment = get_object_or_404(
        Payment.objects.select_related("term", "status", "student"), pk=payment_id
    )
    return JsonResponse({"record": {
        "id": payment.pk,
        "student_code": payment.student.student_code,
        "term_code": payment.term.term_code,
        "tracking_code": payment.tracking_code,
        "amount": str(payment.amount),
        "payment_date": payment.payment_date.isoformat(),
        "created_at": payment.created_at.isoformat(),
        "status": {"code": payment.status.code, "label": payment.status.label} if payment.status_id else None,
    }})


@require_GET
@account_role_required("finance_officer", "admin")
def management_finance_summary_view(request):
    """Financial operations overview; does not invent invoices or tuition debt."""
    payments = Payment.objects.select_related("status")
    successful = payments.filter(status__code="successful")
    ledger = FinancialLedgerEntry.objects.all()
    ledger_debit = ledger.filter(direction=FinancialLedgerEntry.Direction.DEBIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    ledger_credit = ledger.filter(direction=FinancialLedgerEntry.Direction.CREDIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    pending_refund_rows = RefundRequest.objects.filter(refund_review_state__code__in=["pending", "submitted", "in_review"])
    approved_refund_rows = RefundRequest.objects.filter(refund_review_state__code="approved")
    return JsonResponse({
        "total_transactions": payments.count(),
        "successful_transactions": successful.count(),
        "successful_payment_total": str(successful.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")),
        "failed_transactions": payments.filter(status__code="failed").count(),
        "pending_transactions": payments.filter(status__code="pending").count(),
        "pending_refund_requests": pending_refund_rows.count(),
        "pending_refund_requested_total": str(pending_refund_rows.aggregate(total=Sum("refund_value_requested"))["total"] or Decimal("0.00")),
        "approved_refund_requests": approved_refund_rows.count(),
        "approved_refund_requested_total": str(approved_refund_rows.aggregate(total=Sum("refund_value_requested"))["total"] or Decimal("0.00")),
        "refund_settlement_available": False,
        "fee_schedule_versions": TuitionFeeSchedule.objects.count(),
        "active_fee_schedules": TuitionFeeSchedule.objects.filter(is_active=True).count(),
        "ledger_debit_total": str(ledger_debit),
        "ledger_credit_total": str(ledger_credit),
        "ledger_net_movement": str(ledger_debit - ledger_credit),
        "invoice_generation_enabled": False,
        "notice": "این نمای مدیریتی آمار اسناد ثبت‌شده را نشان می‌دهد؛ تا زمان تعریف و تصویب تعرفه‌ها و ثبت بدهی، صورت‌حساب یا بدهی نهایی ایجاد نمی‌شود.",
    })


@require_GET
@account_role_required("finance_officer", "admin")
def management_student_account_statements_view(request):
    """Student/term account summaries and their immutable ledger statement details."""
    query = request.GET.get("q", "").strip()[:80]
    student_code = request.GET.get("student_code", "").strip()[:40]
    term_code = request.GET.get("term", "").strip()[:40]
    entries = FinancialLedgerEntry.objects.select_related(
        "student", "term", "payment"
    ).order_by("posted_at", "pk")
    if term_code:
        entries = entries.filter(term__term_code=term_code)

    if student_code:
        entries = entries.filter(student__student_code=student_code)
        student = Student.objects.filter(student_code=student_code).first()
        if student is None:
            return JsonResponse({"error": "student_not_found", "message": "دانشجویی با این کد یافت نشد."}, status=404)
        debit_total = entries.filter(direction=FinancialLedgerEntry.Direction.DEBIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        credit_total = entries.filter(direction=FinancialLedgerEntry.Direction.CREDIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
        net = debit_total - credit_total
        total = entries.count()
        try:
            page_number = max(1, int(request.GET.get("page", "1")))
            page_size = min(100, max(10, int(request.GET.get("page_size", "50"))))
        except (TypeError, ValueError):
            page_number, page_size = 1, 50
        page = Paginator(entries, page_size).get_page(page_number)
        payload = {
            "student_code": student.student_code,
            "term_code": term_code or "همه نیمسال‌ها",
            "debit_total": str(debit_total),
            "credit_total": str(credit_total),
            "balance_due": str(net),
            "balance_label": "مانده بدهکار" if net > 0 else "مانده بستانکار" if net < 0 else "تسویه بر اساس اسناد دفترکل",
            "total": total, "page": page.number, "page_size": page_size,
            "pages": page.paginator.num_pages, "has_previous": page.has_previous(),
            "has_next": page.has_next(),
            "entries": [{
                "id": row.pk, "term_code": row.term.term_code,
                "entry_type": row.get_entry_type_display(), "direction": row.get_direction_display(),
                "amount": str(row.amount), "description": row.description,
                "posted_at": row.posted_at.isoformat(),
                "tracking_code": row.payment.tracking_code if row.payment_id else "—",
            } for row in page.object_list],
            "notice": "مانده صرفاً از اسناد ثبت‌شده دفترکل محاسبه شده و لزوماً معادل بدهی قطعی شهریه، صورتحساب صادرشده یا وضعیت تسویه بانکی نیست.",
        }
        if request.GET.get("export") == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response.write("\ufeff")
            response["Content-Disposition"] = 'attachment; filename="amoozeshyar-student-statement.csv"'
            writer = csv.writer(response)
            writer.writerow(["کد دانشجویی", student.student_code])
            writer.writerow(["نیمسال", term_code or "همه"])
            writer.writerow(["جمع بدهکار (ریال)", str(debit_total)])
            writer.writerow(["جمع بستانکار (ریال)", str(credit_total)])
            writer.writerow(["مانده بدهکار/بستانکار (ریال)", str(net)])
            writer.writerow([])
            writer.writerow(["شناسه سند", "نیمسال", "نوع سند", "جهت", "مبلغ (ریال)", "شرح", "زمان ثبت", "کد پیگیری"])
            for row in entries[:10000]:
                writer.writerow([row.pk, row.term.term_code, row.get_entry_type_display(), row.get_direction_display(), str(row.amount), row.description, row.posted_at.isoformat(), row.payment.tracking_code if row.payment_id else ""])
            response["X-Export-Row-Limit"] = "10000"
            return response
        return JsonResponse(payload)

    accounts = entries.values(
        "student__student_code", "term__term_code"
    ).annotate(
        debit_total=Sum("amount", filter=Q(direction=FinancialLedgerEntry.Direction.DEBIT)),
        credit_total=Sum("amount", filter=Q(direction=FinancialLedgerEntry.Direction.CREDIT)),
        entry_count=Count("pk"),
    ).order_by("student__student_code", "-term__term_code")
    if query:
        accounts = accounts.filter(student__student_code__icontains=query)
    total = accounts.count()
    try:
        page_number = max(1, int(request.GET.get("page", "1")))
        page_size = min(100, max(10, int(request.GET.get("page_size", "50"))))
    except (TypeError, ValueError):
        page_number, page_size = 1, 50
    page = Paginator(accounts, page_size).get_page(page_number)
    rows = []
    for row in page.object_list:
        debit = row["debit_total"] or Decimal("0.00")
        credit = row["credit_total"] or Decimal("0.00")
        balance = debit - credit
        rows.append({
            "student_code": row["student__student_code"],
            "term_code": row["term__term_code"],
            "debit_total": str(debit), "credit_total": str(credit),
            "balance_due": str(balance),
            "balance_label": "بدهکار" if balance > 0 else "بستانکار" if balance < 0 else "صفر",
            "entry_count": row["entry_count"],
        })
    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response.write("\ufeff")
        response["Content-Disposition"] = 'attachment; filename="amoozeshyar-account-balances.csv"'
        writer = csv.writer(response)
        writer.writerow(["کد دانشجویی", "نیمسال", "جمع بدهکار (ریال)", "جمع بستانکار (ریال)", "مانده (ریال)", "تعداد اسناد"])
        # Export the complete filtered result, not only the current UI page.
        # Bound the response to keep large administrative exports predictable.
        for row in accounts[:10000]:
            debit = row["debit_total"] or Decimal("0.00")
            credit = row["credit_total"] or Decimal("0.00")
            writer.writerow([
                row["student__student_code"], row["term__term_code"],
                str(debit), str(credit), str(debit - credit), row["entry_count"],
            ])
        response["X-Export-Row-Limit"] = "10000"
        return response
    return JsonResponse({
        "accounts": rows, "total": total, "page": page.number,
        "page_size": page_size, "pages": page.paginator.num_pages,
        "has_previous": page.has_previous(), "has_next": page.has_next(),
        "filters": {"terms": list(Term.objects.filter(financial_ledger_entries__isnull=False).distinct().order_by("-term_code").values("term_code"))},
        "notice": "مانده‌ها فقط بر پایه اسناد ثبت‌شده دفترکل هستند؛ نبود سند بدهی به معنی نبود بدهی شهریه نیست.",
    })


@require_GET
@account_role_required("finance_officer", "admin")
def management_finance_reconciliation_view(request):
    """Read-only reconciliation between successful payment rows and posted ledger links."""
    successful = Payment.objects.filter(status__code="successful").select_related("term")
    linked_ledger = FinancialLedgerEntry.objects.filter(payment__isnull=False)
    missing_ledger = successful.filter(ledger_entry__isnull=True)
    mismatched_ledger = linked_ledger.filter(
        ~Q(amount=F("payment__amount"))
        | ~Q(student_id=F("payment__student_id"))
        | ~Q(term_id=F("payment__term_id"))
    )
    non_successful_links = linked_ledger.exclude(payment__status__code="successful")
    by_term = list(
        successful.values("term__term_code")
        .annotate(
            successful_payment_count=Count("pk"),
            successful_payment_total=Sum("amount"),
            payments_without_ledger=Count("pk", filter=Q(ledger_entry__isnull=True)),
        )
        .order_by("term__term_code")
    )
    return JsonResponse({
        "successful_payment_count": successful.count(),
        "successful_payment_total": str(successful.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")),
        "successful_payments_without_ledger": missing_ledger.count(),
        "successful_amount_without_ledger": str(missing_ledger.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")),
        "ledger_links_with_mismatched_data": mismatched_ledger.count(),
        "ledger_links_to_non_successful_payments": non_successful_links.count(),
        "ledger_linked_payment_count": linked_ledger.count(),
        "by_term": [{
            "term_code": row["term__term_code"],
            "successful_payment_count": row["successful_payment_count"],
            "successful_payment_total": str(row["successful_payment_total"] or Decimal("0.00")),
            "payments_without_ledger": row["payments_without_ledger"],
        } for row in by_term],
        "notice": "این گزارش فقط مغایرت‌ها را شناسایی می‌کند؛ هیچ پرداخت یا سند دفترکل را تغییر نمی‌دهد. تطبیق موفق به معنی تسویه بانکی یا تأیید تراکنش نزد درگاه نیست.",
    })


@require_GET
@account_role_required("finance_officer", "admin")
def management_ledger_view(request):
    """Role-protected, searchable register of immutable posted ledger entries."""
    entries = FinancialLedgerEntry.objects.select_related(
        "student", "term", "payment"
    ).order_by("-posted_at", "-pk")
    query = request.GET.get("q", "").strip()[:100]
    term_code = request.GET.get("term", "").strip()[:40]
    entry_type = request.GET.get("entry_type", "").strip()[:24]
    direction = request.GET.get("direction", "").strip()[:6]
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    from django.utils.dateparse import parse_date
    if date_from:
        parsed = parse_date(date_from)
        if parsed is None:
            return JsonResponse({"error": "invalid_date_from", "message": "تاریخ شروع معتبر نیست."}, status=400)
        entries = entries.filter(posted_at__date__gte=parsed)
    if date_to:
        parsed = parse_date(date_to)
        if parsed is None:
            return JsonResponse({"error": "invalid_date_to", "message": "تاریخ پایان معتبر نیست."}, status=400)
        entries = entries.filter(posted_at__date__lte=parsed)
    if date_from and date_to and date_from > date_to:
        return JsonResponse({"error": "invalid_date_range", "message": "تاریخ شروع نباید بعد از تاریخ پایان باشد."}, status=400)
    if query:
        entries = entries.filter(
            Q(student__student_code__icontains=query)
            | Q(description__icontains=query)
            | Q(payment__tracking_code__icontains=query)
        )
    if term_code:
        entries = entries.filter(term__term_code=term_code)
    valid_types = {value for value, _ in FinancialLedgerEntry.EntryType.choices}
    valid_directions = {value for value, _ in FinancialLedgerEntry.Direction.choices}
    if entry_type and entry_type not in valid_types:
        return JsonResponse({"error": "invalid_entry_type", "message": "نوع سند معتبر نیست."}, status=400)
    if direction and direction not in valid_directions:
        return JsonResponse({"error": "invalid_direction", "message": "جهت سند معتبر نیست."}, status=400)
    if entry_type:
        entries = entries.filter(entry_type=entry_type)
    if direction:
        entries = entries.filter(direction=direction)

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response.write("\ufeff")
        response["Content-Disposition"] = 'attachment; filename="amoozeshyar-financial-ledger.csv"'
        writer = csv.writer(response)
        writer.writerow(["شناسه سند", "کد دانشجویی", "نیمسال", "نوع سند", "جهت", "مبلغ (ریال)", "شرح", "زمان ثبت", "کد پیگیری"])
        for row in entries[:10000]:
            writer.writerow([
                row.pk, row.student.student_code, row.term.term_code,
                row.get_entry_type_display(), row.get_direction_display(),
                str(row.amount), row.description, row.posted_at.isoformat(),
                row.payment.tracking_code if row.payment_id else "",
            ])
        response["X-Export-Row-Limit"] = "10000"
        return response

    total = entries.count()
    try:
        page_number = max(1, int(request.GET.get("page", "1")))
        page_size = min(100, max(10, int(request.GET.get("page_size", "50"))))
    except (TypeError, ValueError):
        page_number, page_size = 1, 50
    page = Paginator(entries, page_size).get_page(page_number)
    debit_total = entries.filter(direction=FinancialLedgerEntry.Direction.DEBIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    credit_total = entries.filter(direction=FinancialLedgerEntry.Direction.CREDIT).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return JsonResponse({
        "entries": [{
            "id": row.pk, "student_code": row.student.student_code,
            "term_code": row.term.term_code, "entry_type": row.get_entry_type_display(),
            "entry_type_code": row.entry_type, "direction": row.get_direction_display(),
            "direction_code": row.direction, "amount": str(row.amount),
            "description": row.description, "posted_at": row.posted_at.isoformat(),
            "tracking_code": row.payment.tracking_code if row.payment_id else "—",
        } for row in page.object_list],
        "total": total, "page": page.number, "page_size": page_size,
        "pages": page.paginator.num_pages, "has_previous": page.has_previous(),
        "has_next": page.has_next(), "debit_total": str(debit_total),
        "credit_total": str(credit_total),
        "filters": {
            "terms": list(Term.objects.filter(financial_ledger_entries__isnull=False).distinct().order_by("-term_code").values("term_code")),
            "entry_types": [{"code": code, "label": label} for code, label in FinancialLedgerEntry.EntryType.choices],
            "directions": [{"code": code, "label": label} for code, label in FinancialLedgerEntry.Direction.choices],
        },
    })


@require_GET
@account_role_required("finance_officer", "admin")
def secure_payment_status_view(request):
    """Expose gateway readiness only; never expose credentials or accept card data."""
    enabled = bool(getattr(settings, "PAYMENT_GATEWAY_ENABLED", False))
    provider = str(getattr(settings, "PAYMENT_GATEWAY_PROVIDER", "") or "").strip()
    callback_configured = bool(getattr(settings, "PAYMENT_GATEWAY_CALLBACK_URL", ""))
    ready = enabled and bool(provider) and callback_configured
    return JsonResponse({
        "gateway_configured": ready,
        "gateway_enabled": enabled,
        "provider": provider if ready else "تنظیم نشده",
        "callback_configured": callback_configured,
        "card_data_collection": False,
        "payment_processing": False,
        "status": "ready" if ready else "not_configured",
        "notice": "درگاه پرداخت معتبر و تأییدشده پیکربندی نشده است؛ دریافت اطلاعات کارت و پردازش پرداخت غیرفعال است.",
    })


@require_GET
def payments_view(request):
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    payments = Payment.objects.filter(student=student).select_related("term", "status")
    return JsonResponse({"payments": [_payment_data(x) for x in payments]})


@require_GET
def ledger_view(request):
    """Return only the signed-in student's posted ledger movements."""
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    entries = FinancialLedgerEntry.objects.filter(student=student).select_related(
        "term", "payment"
    ).order_by("-posted_at", "-pk")
    debit_total = sum(
        (row.amount for row in entries if row.direction == FinancialLedgerEntry.Direction.DEBIT),
        Decimal("0.00"),
    )
    credit_total = sum(
        (row.amount for row in entries if row.direction == FinancialLedgerEntry.Direction.CREDIT),
        Decimal("0.00"),
    )
    return JsonResponse({
        "entries": [{
            "id": row.pk,
            "term_id": row.term_id,
            "term_code": row.term.term_code,
            "entry_type": row.entry_type,
            "direction": row.direction,
            "amount": str(row.amount),
            "description": row.description,
            "posted_at": row.posted_at.isoformat(),
            "payment_id": row.payment_id,
            "tracking_code": row.payment.tracking_code if row.payment_id else None,
        } for row in entries],
        "debit_total": str(debit_total),
        "credit_total": str(credit_total),
        "net_due": str(debit_total - credit_total),
        "invoice_complete": False,
        "notice": "این گردش حساب فقط اسناد ثبت‌شده را نشان می‌دهد؛ تا زمان تعریف تعرفه و ثبت بدهی شهریه، صورت‌حساب نهایی محسوب نمی‌شود.",
    })


@require_GET
def receipts_view(request):
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    receipts = TuitionReceipt.objects.filter(
        receipt_payment_link__student=student
    ).select_related("receipt_payment_link")
    return JsonResponse({"receipts": [{
        "id": x.pk,
        "serial_code": x.receipt_serial_code,
        "payment_id": x.receipt_payment_link_id,
        "amount": str(x.receipt_payment_link.amount),
        "issued_at": x.receipt_issued_on.isoformat(),
        "document_uri": x.receipt_document_uri,
    } for x in receipts]})


@require_GET
def refunds_view(request):
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    items = RefundRequest.objects.filter(
        refund_payment_link__student=student
    ).select_related("refund_payment_link", "refund_review_state")
    return JsonResponse({"refunds": [_refund_data(x) for x in items]})


@require_POST
def create_refund_view(request):
    student = _authenticated(request)
    if isinstance(student, JsonResponse):
        return student
    try:
        payload = read_json(request)
        payment_id = payload.get("payment_id")
        reason = payload.get("reason")
        if isinstance(payment_id, bool) or not isinstance(payment_id, (int, str)) or not str(payment_id).isdigit() or int(payment_id) <= 0:
            raise APIError("invalid_payment", "A valid payment_id is required.")
        raw_amount = payload.get("amount")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 3000:
            raise APIError("invalid_reason", "A reason of 1 to 3000 characters is required.")
        if isinstance(raw_amount, bool) or raw_amount is None:
            raise APIError("invalid_amount", "A positive amount is required.")
        try:
            amount = Decimal(str(raw_amount))
        except (InvalidOperation, ValueError):
            raise APIError("invalid_amount", "Amount must be a valid decimal number.")
        if (
            not amount.is_finite()
            or amount <= 0
            or amount.as_tuple().exponent < -2
            or amount >= Decimal("10000000000")
        ):
            raise APIError("invalid_amount", "Amount must be positive, below 10,000,000,000, and have at most two decimal places.")
        with transaction.atomic():
            payment = Payment.objects.select_for_update().filter(pk=payment_id, student=student).first()
            if payment is None:
                raise APIError("payment_not_found", "Payment not found.", 404)
            if not payment.status_id or payment.status.code != "successful":
                raise APIError("payment_not_refundable", "Only successful payments can be refunded.", 409)
            # Rejected requests release the reserved amount; pending, approved,
            # and legacy requests without a status remain reserved.
            already_requested = (
                RefundRequest.objects.filter(refund_payment_link=payment)
                .exclude(refund_review_state__code="rejected")
                .aggregate(total=Sum("refund_value_requested"))["total"]
                or Decimal("0")
            )
            if already_requested + amount > payment.amount:
                raise APIError("refund_exceeds_payment", "The requested refund exceeds the unrefunded payment amount.")
            pending = Constant.objects.filter(category="review_status", code="pending", is_active=True).first()
            if pending is None:
                pending = Constant.objects.filter(category="review_status", code="submitted", is_active=True).first()
            if pending is None:
                raise APIError("review_status_unavailable", "The pending review status is not configured.", 503)
            item = RefundRequest.objects.create(
                refund_payment_link=payment,
                refund_value_requested=amount,
                refund_justification_text=reason.strip(),
                refund_review_state=pending,
            )
    except APIError as exc:
        return error_response(exc.code, exc.message, exc.status_code)
    return JsonResponse({"refund": _refund_data(item)}, status=201)


@require_GET
def refund_review_queue_view(request):
    """List pending refund requests for authorized finance reviewers."""
    if not request.user.is_authenticated:
        return error_response("authentication_required", "Authentication is required.", 401)
    account = _reviewer_for_request(request)
    if account is None:
        return error_response("permission_denied", "An active reviewer account is required.", 403)
    role = _normalize_role(account.role.role_name)
    if role not in {"finance_officer", "education_officer", "admin"}:
        return error_response("permission_denied", "This role cannot review refunds.", 403)
    items = (
        RefundRequest.objects.filter(refund_review_state__code__in=["pending", "submitted", "in_review"])
        .select_related("refund_payment_link", "refund_payment_link__student", "refund_review_state")
        .order_by("refund_case_key")
    )
    return JsonResponse({"refunds": [{
        "id": item.pk,
        "student_code": item.refund_payment_link.student.student_code,
        "payment_id": item.refund_payment_link_id,
        "tracking_code": item.refund_payment_link.tracking_code,
        "payment_amount": str(item.refund_payment_link.amount),
        "requested_amount": str(item.refund_value_requested),
        "reason": item.refund_justification_text,
        "status": {"code": item.refund_review_state.code, "label": item.refund_review_state.label},
    } for item in items]})

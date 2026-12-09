"""Student-scoped financial data for Parsa's portal pages."""

from django.db.models import Sum

from apps.core import models as m
from ..common import display, form_for, table, term_code_display
from .forms import LoanRequestForm, RefundRequestForm, ScholarshipForm


def _money(value):
    """Use the amount unit already used by the portal's financial summary."""
    return f"{value or 0:,.0f} ریال"


def build(slug, student, term, request):
    if slug == "financial-aid":
        scholarship_rows = m.ScholarshipApplication.objects.filter(
            scholarship_applicant=student
        ).select_related("scholarship_status")
        loan_rows = m.LoanRequest.objects.filter(student=student).select_related(
            "term"
        ).prefetch_related("installments")
        action = request.POST.get("application_kind") if request.method == "POST" else None
        scholarship_form = ScholarshipForm(
            request.POST if action in (None, "scholarship") and request.method == "POST" else None,
            student=student, person=request.user, term=term,
        )
        loan_form = LoanRequestForm(
            request.POST if action == "loan" else None,
            student=student, person=request.user, term=term,
        )
        return {
            "scholarship_form": scholarship_form,
            "loan_form": loan_form,
            "tables": [
                table(
                    "پیگیری درخواست‌های بورسیه",
                    ["نوع", "دلیل", "تاریخ", "وضعیت"],
                    ((row.scholarship_type, row.scholarship_reason,
                      row.scholarship_submitted_at, row.scholarship_status)
                     for row in scholarship_rows),
                ),
                table(
                    "درخواست‌های وام و اقساط مصوب",
                    ["مبلغ", "تعداد اقساط", "وضعیت", "برنامه اقساط"],
                    ((
                        _money(row.amount), row.installment_count,
                        dict(m.LoanRequest.Status.choices).get(row.status, row.status),
                        "؛ ".join(
                            f"قسط {part.installment_number}: {part.amount:,.2f} ریال تا {part.due_date.isoformat()}"
                            for part in row.installments.all()
                        ) or "پس از تأیید امور مالی برنامه‌ریزی می‌شود",
                    ) for row in loan_rows),
                ),
            ],
        }

    # Every query stays scoped to the signed-in student's selected profile.
    all_payments = m.Payment.objects.filter(student=student).select_related(
        "term", "status", "term__semester"
    )
    term_payments = all_payments.filter(term=term) if term else all_payments
    data = {"finance_term_label": term_code_display(term) if term else "همهٔ نیمسال‌ها"}

    if slug == "payments":
        # This page is the student's transaction history and receipt/refund workspace only.
        data["payment_rows"] = term_payments.order_by("-payment_date", "-pk")
        action = request.POST.get("finance_action") if request.method == "POST" else None
        data["refund_form"] = RefundRequestForm(
            request.POST if action == "refund" else None, student=student
        )
        data["refund_rows"] = m.RefundRequest.objects.filter(
            refund_payment_link__student=student
        ).select_related("refund_payment_link", "refund_review_state").order_by("-refund_case_key")
        data["receipt_rows"] = m.TuitionReceipt.objects.filter(
            receipt_payment_link__student=student
        ).select_related("receipt_payment_link").order_by("-receipt_issued_on")
        data["failed_payment"] = term_payments.filter(status__code="failed").order_by(
            "-payment_date", "-pk"
        ).first()
        data["finance_actions"] = [
            {"slug": "secure-payment", "label": "پرداخت مانده"},
            {"slug": "support", "label": "گزارش مغایرت"},
        ]
    elif slug == "secure-payment":
        data["finance_notice"] = (
            "درگاه پرداخت رسمی هنوز به سامانه متصل و تأیید نشده است؛ بنابراین در این بخش "
            "هیچ فرم دریافت اطلاعات بانکی، درخواست برداشت یا تراکنش ساختگی نمایش داده نمی‌شود. "
            "پس از اتصال درگاه معتبر، فرایند پرداخت امن از همین بخش فعال خواهد شد."
        )
        data["finance_actions"] = [
            {"slug": "payments", "label": "مشاهده سوابق و رسیدهای پرداخت"},
            {"slug": "tuition", "label": "مشاهده گردش حساب و وضعیت مالی"},
        ]
    elif slug == "tuition":
        # Financial management owns the ledger and semester-level aggregates.
        # Keep this page focused on ledger movements. Payment totals belong to
        # the payment-history page and must not be repeated here.
        data["finance_summary"] = [
            {"label": "مانده قدیمی پرونده (صرفاً مرجع؛ غیرمحاسباتی)", "value": _money(student.tuition_debt)},
        ]
        ledger_query = m.FinancialLedgerEntry.objects.filter(student=student).select_related(
            "term", "payment"
        )
        if term:
            ledger_query = ledger_query.filter(term=term)
        data["ledger_rows"] = list(ledger_query.order_by("-posted_at", "-pk"))
        debit_total = sum(
            (row.amount for row in data["ledger_rows"] if row.direction == m.FinancialLedgerEntry.Direction.DEBIT),
            0,
        )
        credit_total = sum(
            (row.amount for row in data["ledger_rows"] if row.direction == m.FinancialLedgerEntry.Direction.CREDIT),
            0,
        )
        data["ledger_debit_total"] = _money(debit_total)
        data["ledger_credit_total"] = _money(credit_total)
        data["ledger_net_movement"] = _money(debit_total - credit_total)


    return data

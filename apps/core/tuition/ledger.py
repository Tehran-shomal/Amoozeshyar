"""Posting and querying the append-only student financial ledger."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, DecimalField, Sum, Value, When
from django.utils import timezone

from apps.core.models import FinancialLedgerEntry, Payment


@transaction.atomic
def post_successful_payment(payment_or_id):
    """Post one successful payment exactly once; pending/failed payments never enter the ledger."""
    payment_id = getattr(payment_or_id, "pk", payment_or_id)
    payment = (
        Payment.objects.select_for_update()
        .select_related("student", "term", "status")
        .get(pk=payment_id)
    )
    if not payment.status_id or payment.status.code != "successful":
        raise ValueError("Only successful payments can be posted to the financial ledger.")

    key = f"payment:{payment.pk}"
    entry, created = FinancialLedgerEntry.objects.get_or_create(
        idempotency_key=key,
        defaults={
            "student": payment.student,
            "term": payment.term,
            "entry_type": FinancialLedgerEntry.EntryType.PAYMENT,
            "direction": FinancialLedgerEntry.Direction.CREDIT,
            "amount": payment.amount,
            "payment": payment,
            "description": f"پرداخت ثبت‌شده با کد پیگیری {payment.tracking_code}",
            "posted_at": payment.payment_date or timezone.now(),
        },
    )
    if (
        entry.student_id != payment.student_id
        or entry.term_id != payment.term_id
        or entry.payment_id != payment.pk
        or entry.amount != payment.amount
        or entry.entry_type != FinancialLedgerEntry.EntryType.PAYMENT
        or entry.direction != FinancialLedgerEntry.Direction.CREDIT
    ):
        raise ValueError("The ledger idempotency key is already bound to different financial data.")
    return entry, created


def get_student_ledger_net_due(student, term=None):
    """Return debits minus credits; this is not a tuition invoice until charges are posted."""
    entries = FinancialLedgerEntry.objects.filter(student=student)
    if term is not None:
        entries = entries.filter(term=term)
    totals = entries.aggregate(
        debits=Sum(
            Case(
                When(direction=FinancialLedgerEntry.Direction.DEBIT, then="amount"),
                default=Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=20, decimal_places=2),
            )
        ),
        credits=Sum(
            Case(
                When(direction=FinancialLedgerEntry.Direction.CREDIT, then="amount"),
                default=Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=20, decimal_places=2),
            )
        ),
    )
    return (totals["debits"] or Decimal("0.00")) - (totals["credits"] or Decimal("0.00"))


def get_student_tuition_ledger_net_due(student):
    """Return posted tuition balance only after an authoritative tuition charge exists.

    Payment-only history is not treated as a debt, and unrelated ledger categories
    (for example loan movements) do not participate in the registration guard.
    """
    tuition_types = (
        FinancialLedgerEntry.EntryType.TUITION_CHARGE,
        FinancialLedgerEntry.EntryType.PAYMENT,
        FinancialLedgerEntry.EntryType.REFUND,
    )
    entries = FinancialLedgerEntry.objects.filter(
        student=student, entry_type__in=tuition_types
    )
    if not entries.filter(
        entry_type=FinancialLedgerEntry.EntryType.TUITION_CHARGE
    ).exists():
        return Decimal("0.00")
    totals = entries.aggregate(
        debits=Sum(
            Case(
                When(direction=FinancialLedgerEntry.Direction.DEBIT, then="amount"),
                default=Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=20, decimal_places=2),
            )
        ),
        credits=Sum(
            Case(
                When(direction=FinancialLedgerEntry.Direction.CREDIT, then="amount"),
                default=Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=20, decimal_places=2),
            )
        ),
    )
    return (totals["debits"] or Decimal("0.00")) - (totals["credits"] or Decimal("0.00"))

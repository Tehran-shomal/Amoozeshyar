from django.db import migrations


def backfill_successful_payments(apps, schema_editor):
    Payment = apps.get_model("core", "Payment")
    LedgerEntry = apps.get_model("core", "FinancialLedgerEntry")
    db = schema_editor.connection.alias
    for payment in Payment.objects.using(db).select_related("status").iterator():
        if not payment.status_id or payment.status.code != "successful":
            continue
        LedgerEntry.objects.using(db).get_or_create(
            idempotency_key=f"payment:{payment.pk}",
            defaults={
                "student_id": payment.student_id,
                "term_id": payment.term_id,
                "entry_type": "payment",
                "direction": "credit",
                "amount": payment.amount,
                "payment_id": payment.pk,
                "description": f"ثبت تاریخی پرداخت با کد پیگیری {payment.tracking_code}",
                "posted_at": payment.payment_date,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0015_financial_ledger_entry_schema"),
    ]

    operations = [
        migrations.RunPython(backfill_successful_payments, migrations.RunPython.noop),
    ]

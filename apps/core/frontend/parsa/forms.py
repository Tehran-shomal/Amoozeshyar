from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from apps.core import models as m
from ..common import OwnedModelForm


class ScholarshipForm(OwnedModelForm):
    owner_field = "scholarship_applicant"
    status_field = "scholarship_status"

    class Meta:
        model = m.ScholarshipApplication
        fields = ["scholarship_type", "scholarship_reason"]
        labels = {"scholarship_type": "نوع تسهیلات", "scholarship_reason": "دلیل درخواست"}


class LoanRequestForm(forms.ModelForm):
    """Student-owned loan request; review state and reviewer fields stay server-side."""
    amount = forms.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"), label="مبلغ تسهیلات (ریال)")
    installment_count = forms.IntegerField(min_value=1, max_value=2147483647, label="تعداد اقساط درخواستی")
    reason = forms.CharField(max_length=3000, required=False, label="توضیحات درخواست", widget=forms.Textarea(attrs={"rows": 3}))

    class Meta:
        model = m.LoanRequest
        fields = ["term", "amount", "installment_count", "reason"]
        labels = {
            "term": "نیمسال مرتبط",
            "amount": "مبلغ تسهیلات (ریال)",
            "installment_count": "تعداد اقساط درخواستی",
            "reason": "توضیحات درخواست",
        }

    def __init__(self, *args, student, person, term=None, **kwargs):
        self.student = student
        super().__init__(*args, **kwargs)
        self.fields["term"].required = False
        self.fields["term"].queryset = m.Term.objects.order_by("-start_date")
        self.fields["amount"].help_text = "مبلغ باید مثبت و حداکثر دارای دو رقم اعشار باشد."
        self.fields["reason"].required = False

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.student = self.student
        instance.status = m.LoanRequest.Status.PENDING_STUDENT_AFFAIRS
        if commit:
            instance.save()
        return instance


class RefundRequestForm(forms.ModelForm):
    """Create a refund request against one of the signed-in student's successful payments."""
    amount = forms.DecimalField(
        max_digits=15, decimal_places=2, min_value=Decimal("0.01"),
        label="مبلغ درخواستی (ریال)",
    )

    class Meta:
        model = m.RefundRequest
        fields = ["refund_payment_link", "amount", "refund_justification_text"]
        labels = {
            "refund_payment_link": "تراکنش پرداخت",
            "refund_justification_text": "دلیل درخواست استرداد",
        }
        widgets = {"refund_justification_text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, student, **kwargs):
        self.student = student
        super().__init__(*args, **kwargs)
        self.fields["refund_payment_link"].queryset = m.Payment.objects.filter(
            student=student, status__code="successful"
        ).select_related("term").order_by("-payment_date", "-pk")
        self.fields["refund_payment_link"].label_from_instance = lambda payment: (
            f"{payment.tracking_code} — {payment.amount:,.0f} ریال — {payment.term.term_code}"
        )
        self.fields["refund_justification_text"].max_length = 3000
        self.fields["refund_justification_text"].label = "دلیل درخواست استرداد"

    def clean(self):
        cleaned = super().clean()
        payment = cleaned.get("refund_payment_link")
        amount = cleaned.get("amount")
        if payment and amount:
            already_requested = m.RefundRequest.objects.filter(
                refund_payment_link=payment
            ).exclude(refund_review_state__code="rejected").aggregate(
                total=Sum("refund_value_requested")
            )["total"] or Decimal("0")
            if already_requested + amount > payment.amount:
                self.add_error("amount", "مبلغ درخواست از ماندهٔ قابل استرداد این پرداخت بیشتر است.")
        reason = cleaned.get("refund_justification_text")
        if reason is not None and not reason.strip():
            self.add_error("refund_justification_text", "ثبت دلیل درخواست الزامی است.")
        return cleaned

    def save(self, commit=True):
        if not commit:
            raise ValueError("Refund requests must be saved atomically.")
        payment = self.cleaned_data["refund_payment_link"]
        with transaction.atomic():
            locked_payment = m.Payment.objects.select_for_update().filter(
                pk=payment.pk, student=self.student, status__code="successful"
            ).first()
            if locked_payment is None:
                raise ValidationError("تراکنش انتخاب‌شده دیگر قابل استرداد نیست.")
            reserved = m.RefundRequest.objects.filter(
                refund_payment_link=locked_payment
            ).exclude(refund_review_state__code="rejected").aggregate(
                total=Sum("refund_value_requested")
            )["total"] or Decimal("0")
            amount = self.cleaned_data["amount"]
            if reserved + amount > locked_payment.amount:
                raise ValidationError("ماندهٔ قابل استرداد پرداخت تغییر کرده است؛ مبلغ را دوباره بررسی کنید.")
            status = m.Constant.objects.filter(
                category="review_status", code__in=["pending", "submitted"], is_active=True
            ).order_by("code").first()
            if status is None:
                raise ValidationError("وضعیت اولیهٔ بررسی درخواست استرداد در سامانه تنظیم نشده است.")
            return m.RefundRequest.objects.create(
                refund_payment_link=locked_payment,
                refund_value_requested=amount,
                refund_justification_text=self.cleaned_data["refund_justification_text"].strip(),
                refund_review_state=status,
            )

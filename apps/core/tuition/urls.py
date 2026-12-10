from django.urls import path

from apps.core.tuition import views
from apps.core.tuition import loans as loan_views

app_name = "tuition"
urlpatterns = [
    path("fee-schedules/", views.fee_schedules_view, name="fee-schedules"),
    path("fee-schedules/<int:schedule_id>/approve/", views.approve_fee_schedule_view, name="fee-schedule-approve"),
    path("fee-schedules/<int:schedule_id>/deactivate/", views.deactivate_fee_schedule_view, name="fee-schedule-deactivate"),
    path("enrollments/quote/", views.enrollment_tuition_quote_view, name="enrollment-tuition-quote"),
    path("offerings/<int:offering_id>/quote/", views.course_quote_view, name="course-quote"),
    path("payments/", views.payments_view, name="payments"),
    path("management/payments/", views.management_payments_view, name="management-payments"),
    path("management/payments/<int:payment_id>/", views.management_payment_detail_view, name="management-payment-detail"),
    path("management/finance-summary/", views.management_finance_summary_view, name="management-finance-summary"),
    path("management/ledger/", views.management_ledger_view, name="management-ledger"),
    path("management/finance-reconciliation/", views.management_finance_reconciliation_view, name="management-finance-reconciliation"),
    path("management/account-statements/", views.management_student_account_statements_view, name="management-account-statements"),
    path("management/secure-payment-status/", views.secure_payment_status_view, name="management-secure-payment-status"),
    path("ledger/", views.ledger_view, name="ledger"),
    path("receipts/", views.receipts_view, name="receipts"),
    path("refunds/", views.refunds_view, name="refunds"),
    path("refunds/review-queue/", views.refund_review_queue_view, name="refund-review-queue"),
    path("refunds/create/", views.create_refund_view, name="refund-create"),
    path("loans/review-queue/", loan_views.loan_review_queue_view, name="loan-review-queue"),
    path("loans/", loan_views.loans_view, name="loans"),
    path("loans/<int:loan_id>/", loan_views.loan_detail_view, name="loan-detail"),
    path("loans/<int:loan_id>/review/", loan_views.review_loan_view, name="loan-review"),
]

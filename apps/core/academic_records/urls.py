from django.urls import path
from apps.core.academic_records import views

app_name = "academic_records"
urlpatterns = [
    path("graduation-audits/", views.graduation_audits_view, name="graduation-audits"),
    path("graduation-audits/create/", views.graduation_audit_create_view, name="graduation-audit-create"),
    path("graduation-audits/<int:audit_id>/status/", views.graduation_audit_status_view, name="graduation-audit-status"),
    path("educational-change-logs/", views.educational_change_logs_view, name="educational-change-logs"),
    path("educational-change-logs/create/", views.educational_change_log_create_view, name="educational-change-log-create"),
    path("thesis-progress-reports/", views.thesis_progress_reports_view, name="thesis-progress-reports"),
    path("thesis-progress-reports/create/", views.thesis_progress_report_create_view, name="thesis-progress-report-create"),
    path("thesis-progress-reports/<int:report_id>/review/", views.thesis_progress_report_review_view, name="thesis-progress-report-review"),
    path("thesis-progress-reports/<int:report_id>/", views.thesis_progress_report_detail_view, name="thesis-progress-report-detail"),
]

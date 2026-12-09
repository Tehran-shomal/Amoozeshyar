from django.urls import path
from apps.core.reports import views

app_name = "reports"
urlpatterns = [
    path("academic-summary/", views.academic_summary_view, name="academic-summary"),
    path("academic-summary/export.csv", views.academic_summary_csv_view, name="academic-summary-csv"),
]

from django.urls import path
from apps.core.scholarships import views

app_name = "scholarships"
urlpatterns = [
    path("applications/", views.scholarship_applications_view, name="list"),
    path("applications/create/", views.create_scholarship_application_view, name="create"),
    path("applications/management/", views.scholarship_management_queue_view, name="management-queue"),
    path("applications/<int:application_id>/", views.scholarship_application_detail_view, name="detail"),
]

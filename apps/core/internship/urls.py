from django.urls import path
from apps.core.internship import views

app_name = "internship"
urlpatterns = [
    path("", views.internship_list_view, name="list"),
    path("create/", views.internship_create_view, name="create"),
    path("management/", views.internship_management_queue_view, name="management-queue"),
    path("legacy-requests/", views.legacy_requests_view, name="legacy-requests"),
    path("legacy-requests/<int:request_id>/", views.legacy_request_detail_view, name="legacy-request-detail"),
    path("<int:internship_id>/", views.internship_detail_view, name="detail"),
]

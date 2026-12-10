from django.urls import path
from apps.core.student_services import views

app_name = "student_services"
urlpatterns = [
    path("types/", views.service_types_view, name="types"),
    path("requests/", views.service_requests_view, name="list"),
    path("requests/management/", views.service_management_queue_view, name="management-list"),
    path("requests/create/", views.create_service_request_view, name="create"),
    path("requests/<int:request_id>/", views.service_request_detail_view, name="detail"),
]

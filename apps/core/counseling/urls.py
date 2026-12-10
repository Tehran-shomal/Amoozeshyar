from django.urls import path
from apps.core.counseling import views

app_name = "counseling"
urlpatterns = [
    path("teachers/", views.teachers_view, name="teachers"),
    path("appointments/", views.appointments_view, name="list"),
    path("appointments/assigned/", views.assigned_appointments_view, name="assigned"),
    path("appointments/<int:appointment_id>/status/", views.update_appointment_status_view, name="status"),
    path("appointments/create/", views.create_appointment_view, name="create"),
    path("appointments/<int:appointment_id>/", views.appointment_detail_view, name="detail"),
]

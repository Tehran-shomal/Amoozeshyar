from django.urls import path

from apps.core.notifications import views

app_name = "notifications"

urlpatterns = [
    path("", views.notifications_list_view, name="list"),
    path("read-all/", views.mark_all_notifications_read_view, name="read-all"),
    path("<int:notification_id>/read/", views.mark_notification_read_view, name="read"),
]

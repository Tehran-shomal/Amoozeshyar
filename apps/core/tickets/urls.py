from django.urls import path

from apps.core.tickets import views

app_name = "tickets"

urlpatterns = [
    path("categories/", views.categories_view, name="categories"),
    path("", views.tickets_view, name="list-create"),
    path("<int:ticket_id>/", views.ticket_detail_view, name="detail"),
    path("<int:ticket_id>/replies/", views.ticket_reply_view, name="reply"),
    path("<int:ticket_id>/status/", views.ticket_status_view, name="status"),
]

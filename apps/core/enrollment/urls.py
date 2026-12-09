from django.urls import path

from apps.core.enrollment import views

app_name = "enrollment"
urlpatterns = [
    path("", views.enrollment_list_view, name="list"),
    path("register/<int:offering_id>/", views.register_view, name="register"),
    path("drop/<int:enrollment_id>/", views.drop_view, name="drop"),
]

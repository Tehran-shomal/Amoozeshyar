from django.urls import path
from apps.core.online_exam import views

app_name = "online_exam"
urlpatterns = [
    path("", views.exams_view, name="list"),
    path("results/", views.results_view, name="results"),
    path("manage/", views.manage_exams_view, name="manage-list"),
    path("manage/create/", views.create_exam_view, name="manage-create"),
    path("manage/<int:exam_id>/", views.update_exam_view, name="manage-update"),
    path("manage/<int:exam_id>/delete/", views.delete_exam_view, name="manage-delete"),
    path("manage/<int:exam_id>/questions/", views.manage_exam_questions_view, name="manage-questions"),
    path("manage/<int:exam_id>/publish/", views.publish_exam_view, name="manage-publish"),
    path("manage/<int:exam_id>/attempts/", views.manage_exam_attempts_view, name="manage-attempts"),
    path("attempts/<int:attempt_id>/grade/", views.grade_exam_attempt_view, name="attempt-grade"),
    path("<int:exam_id>/attempts/start/", views.start_exam_attempt_view, name="attempt-start"),
    path("attempts/<int:attempt_id>/", views.exam_attempt_detail_view, name="attempt-detail"),
    path("attempts/<int:attempt_id>/answers/", views.save_exam_answer_view, name="attempt-answer"),
    path("attempts/<int:attempt_id>/submit/", views.submit_exam_attempt_view, name="attempt-submit"),
]

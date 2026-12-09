from django.urls import path
from apps.core.campus_operations import views

app_name = "campus_operations"
urlpatterns = [
    path("admin/academic-scopes/", views.academic_scopes_list_view, name="academic-scopes"),
    path("admin/academic-scopes/create/", views.academic_scope_create_view, name="academic-scope-create"),
    path("admin/academic-scopes/<int:scope_id>/", views.academic_scope_update_view, name="academic-scope-update"),
    path("admin/academic-scopes/<int:scope_id>/delete/", views.academic_scope_delete_view, name="academic-scope-delete"),
    path("constants/", views.constant_list_view, name="constants"),
    path("admin/constants/", views.constant_admin_list_view, name="constant-admin-list"),
    path("admin/constants/create/", views.constant_create_view, name="constant-create"),
    path("admin/constants/<int:constant_id>/", views.constant_update_view, name="constant-update"),
    path("admin/roles/", views.role_list_view, name="roles"),
    path("admin/roles/create/", views.role_create_view, name="role-create"),
    path("admin/roles/<int:role_id>/", views.role_update_view, name="role-update"),
    path("lesson-groups/", views.lesson_group_list_view, name="lesson-groups"),
    path("lesson-groups/create/", views.lesson_group_create_view, name="lesson-group-create"),
    path("lesson-groups/<int:group_id>/", views.lesson_group_update_view, name="lesson-group-update"),
    path("lesson-groups/<int:group_id>/delete/", views.lesson_group_delete_view, name="lesson-group-delete"),
    path("parking-passes/", views.parking_pass_list_view, name="parking-passes"),
    path("parking-passes/create/", views.parking_pass_create_view, name="parking-pass-create"),
    path("parking-passes/<int:pass_id>/", views.parking_pass_update_view, name="parking-pass-update"),
    path("online-classes/", views.online_class_list_view, name="online-classes"),
    path("online-classes/create/", views.online_class_create_view, name="online-class-create"),
    path("online-classes/<int:class_id>/", views.online_class_update_view, name="online-class-update"),
    path("online-classes/<int:class_id>/delete/", views.online_class_delete_view, name="online-class-delete"),
]

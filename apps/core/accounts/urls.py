from django.urls import path

from apps.core.accounts import views, management_views

app_name = "accounts"
urlpatterns = [
    path("csrf/", views.csrf_token_view, name="csrf"),
    path("login/", views.login_view, name="login"),
    path("login/mfa/", views.verify_mfa_login_view, name="login-mfa"),
    path("mfa/status/", views.mfa_status_view, name="mfa-status"),
    path("mfa/enrollment/start/", views.mfa_enrollment_start_view, name="mfa-enrollment-start"),
    path("mfa/enrollment/confirm/", views.mfa_enrollment_confirm_view, name="mfa-enrollment-confirm"),
    path("mfa/disable/", views.mfa_disable_view, name="mfa-disable"),
    path("logout/", views.logout_view, name="logout"),
    path("me/", views.me_view, name="me"),
    path("role-accounts/", management_views.role_accounts_view, name="role-accounts"),
    path("role-accounts/create/", management_views.create_role_account_view, name="role-account-create"),
    path("role-accounts/<int:account_id>/", management_views.update_role_account_view, name="role-account-update"),
]

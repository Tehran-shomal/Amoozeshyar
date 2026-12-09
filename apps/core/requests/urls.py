from django.urls import path

from apps.core.requests import views

app_name = "requests"
urlpatterns = [
    path("transfers/", views.transfer_requests_view, name="transfers"),
    path("management/transfers/", views.transfer_management_queue_view, name="management-transfers"),
    path("transfers/<int:request_id>/", views.transfer_request_detail_view, name="transfer-detail"),
    path("credit-transfers/", views.credit_transfer_requests_view, name="credit-transfers"),
    path("management/credit-transfers/", views.credit_transfer_management_queue_view, name="management-credit-transfers"),
    path("credit-transfers/<int:request_id>/", views.credit_transfer_request_detail_view, name="credit-transfer-detail"),
    path("<slug:request_type>/<int:request_id>/review/", views.review_view, name="review"),
]

from django.urls import path
from apps.core.thesis import views

app_name = "thesis"
urlpatterns = [
    path("proposals/", views.proposals_view, name="list"),
    path("proposals/management/", views.proposal_management_queue_view, name="management-list"),
    path("proposals/create/", views.create_proposal_view, name="create"),
    path("proposals/<int:proposal_id>/review/", views.review_proposal_view, name="review"),
    path("proposals/<int:proposal_id>/", views.proposal_detail_view, name="detail"),
]

from django.urls import path

from . import views

urlpatterns = [
    path('claims/', views.ClaimListView.as_view(), name='claims'),
    path('claims/<int:claim_id>/', views.ClaimDetailView.as_view(), name='claim_detail'),
    path('claims/<int:claim_id>/documents/', views.UploadView.as_view(), name='claim_upload'),
    path('claims/<int:claim_id>/submit/', views.SubmitView.as_view(), name='claim_submit'),
    path('claim-documents/<int:document_id>/', views.DocumentView.as_view(), name='claim_document'),
    path('claim-guides/<str:product_type>/', views.GuideView.as_view(), name='claim_guide'),
    path('claimable-policies/', views.ClaimablePoliciesView.as_view(), name='claimable_policies'),
]

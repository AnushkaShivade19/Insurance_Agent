from django.urls import path

from .views import AssessmentView

urlpatterns = [path("claims/<int:claim_id>/assessment/", AssessmentView.as_view(), name="claim_assessment")]

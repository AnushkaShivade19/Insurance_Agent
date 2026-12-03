from django.urls import path

from . import views

urlpatterns = [
    path("chat/feedback/", views.FeedbackView.as_view(), name="chat_feedback"),
    path("evals/summary/", views.SummaryView.as_view(), name="evals_summary"),
    path("evals/traces/", views.TraceListView.as_view(), name="evals_traces"),
]

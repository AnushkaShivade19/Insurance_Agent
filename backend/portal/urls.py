from django.urls import path

from . import views

urlpatterns = [
    path("config/", views.ConfigView.as_view(), name="config"),
    path("language/", views.LanguageView.as_view(), name="set_language"),
    path("messages/<str:code>/", views.MessagesView.as_view(), name="messages"),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
]

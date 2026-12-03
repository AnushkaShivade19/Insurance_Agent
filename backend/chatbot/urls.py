from django.urls import path

from . import views

urlpatterns = [
    path("messages/", views.message_view, name="chat_message"),
    path("history/", views.history_view, name="chat_history"),
    path("reset/", views.reset_view, name="chat_reset"),
]

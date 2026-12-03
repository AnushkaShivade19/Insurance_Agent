from django.urls import path

from . import views

urlpatterns = [
    path("transcribe/", views.transcribe_view, name="speech_transcribe"),
    path("synthesize/", views.synthesize_view, name="speech_synthesize"),
]

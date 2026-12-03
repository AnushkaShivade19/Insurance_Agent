from django.urls import path

from . import views

urlpatterns = [
    path('me/', views.MeView.as_view(), name='me'),
    path('me/profile/', views.ProfileView.as_view(), name='profile'),
    path('auth/register/', views.RegisterView.as_view(), name='register'),
    path('auth/login/', views.LoginView.as_view(), name='login'),
    path('auth/logout/', views.LogoutView.as_view(), name='logout'),
    path('agents/', views.AgentListView.as_view(), name='agent_list'),
]

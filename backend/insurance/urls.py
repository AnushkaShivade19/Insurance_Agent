from django.urls import path

from . import views

urlpatterns = [
    path('products/', views.ProductListView.as_view(), name='products'),
    path('products/<int:pk>/', views.ProductDetailView.as_view(), name='product_detail'),
    path('products/<int:pk>/audio/', views.ProductAudioView.as_view(), name='product_audio'),
    path('products/<int:pk>/buy/', views.BuyView.as_view(), name='buy_policy'),
    path('policies/<int:pk>/', views.MyPolicyView.as_view(), name='my_policy'),
    path('policies/<int:pk>/renew/', views.RenewView.as_view(), name='renew_policy'),
    path('products/<int:pk>/callback/', views.CallbackView.as_view(), name='talk_to_agent'),
    path('policy-documents/', views.PolicyDocumentListView.as_view(), name='policy_documents'),
    path('real-policies/', views.RealPolicyListView.as_view(), name='real_policies'),
    path('real-policies/<slug:policy_id>/', views.RealPolicyView.as_view(), name='real_policy'),
    path('real-policies/<slug:policy_id>/audio/', views.RealPolicyAudioView.as_view(), name='real_policy_audio'),
    path('knowledge/', views.KnowledgeView.as_view(), name='knowledge_hub'),
]

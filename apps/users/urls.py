from django.urls import path
from .views import CitizenProfileAPIView, RegisterAPIView, LoginAPIView, LogoutAPIView, MeAPIView, TokenRefreshAPIView, VerifyEmailAPIView

urlpatterns = [
    path('register/', RegisterAPIView.as_view(), name='register'),
    path('verify-email/<uidb64>/<token>/', VerifyEmailAPIView.as_view(), name='verify-email'),
    path('login/', LoginAPIView.as_view(), name='login'),
    path('logout/', LogoutAPIView.as_view(), name='logout'),
    path('refresh/', TokenRefreshAPIView.as_view(), name='token_refresh'),
    path('me/', MeAPIView.as_view(), name='me'),
    path('profile/citizen/', CitizenProfileAPIView.as_view(), name='citizen-profile'),
]

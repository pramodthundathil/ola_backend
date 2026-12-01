"""
Yappy URL Configuration.
"""

from django.urls import path
from .views import YappyLoginAPIView, YappyLogoutAPIView

urlpatterns = [
    path('login', YappyLoginAPIView.as_view(), name='yappy-app-login'),
    path('login/', YappyLoginAPIView.as_view(), name='yappy-app-login-slash'),
    path('logout', YappyLogoutAPIView.as_view(), name='yappy-app-logout'),
    path('logout/', YappyLogoutAPIView.as_view(), name='yappy-app-logout-slash'),
]

from django.urls import path 
from . import views 
from .yappy_views import (
    YappyLoginAPIView,
    YappyLogoutAPIView,
    YappyHistoryAPIView,
    YappyTransactionDetailAPIView,
    YappyPaymentMethodsAPIView
)

urlpatterns = [
     # Device Enrollment CRUD
    path('device-enrollment/', views.DeviceEnrollmentAPIView.as_view(), name='device-enrollment-list-create'),
    path('device-enrollment/<int:id>/', views.DeviceEnrollmentAPIView.as_view(), name='device-enrollment-detail-update'),
    
    # Device Lock/Unlock (Admin only)
    path('device-lock/', views.DeviceLockAPIView.as_view(), name='device-lock'),
    path('device-unlock/', views.DeviceLockAPIView.as_view(), name='device-unlock'),


    path("experian/score/test/",views.APCScoreAPIView.as_view(),name="experian_score_test"),

    # Trustonic Integration
    path('trustonic/upload/', views.TrustonicInventoryUploadAPIView.as_view(), name='trustonic-inventory-upload'),
    path('trustonic/query/', views.TrustonicDeviceQueryAPIView.as_view(), name='trustonic-device-query'),
    path('trustonic/inventory/query/', views.TrustonicInventoryQueryAPIView.as_view(), name='trustonic-inventory-query'),
    path('trustonic/v1/state/query/', views.TrustonicV1StateQueryAPIView.as_view(), name='trustonic-v1-state-query'),
    path('trustonic/v2/state/query/', views.TrustonicV2StateQueryAPIView.as_view(), name='trustonic-v2-state-query'),
    path('trustonic/uploaded-devices/', views.TrustonicUploadedDevicesListAPIView.as_view(), name='trustonic-uploaded-devices-list'),
    path('trustonic/uploaded-devices/<int:id>/', views.TrustonicUploadedDevicesListAPIView.as_view(), name='trustonic-uploaded-device-delete'),
    path('trustonic/notify/', views.TrustonicDeviceNotifyAPIView.as_view(), name='trustonic-device-notify'),
    path('trustonic/v2/devices/query/', views.TrustonicV2DevicesQueryAPIView.as_view(), name='trustonic-v2-devices-query'),
    path('trustonic/v1/devices/query/', views.TrustonicV1DevicesQueryAPIView.as_view(), name='trustonic-v1-devices-query'),
    path('trustonic/v2/service/activate/', views.TrustonicV2ServiceActivateAPIView.as_view(), name='trustonic-v2-service-activate'),
    path('trustonic/v2/service/status/', views.TrustonicV2ServiceStatusAPIView.as_view(), name='trustonic-v2-service-status'),
    path('trustonic/lock/', views.TrustonicDeviceLockV1APIView.as_view(), name='trustonic-device-lock-v1'),
    path('trustonic/v2/device/lock/', views.TrustonicV2DeviceLockAPIView.as_view(), name='trustonic-v2-device-lock'),
    path('trustonic/v2/inventory/', views.TrustonicV2InventoryStatusAPIView.as_view(), name='trustonic-v2-inventory-status'),
    path('trustonic/pinunlock/', views.TrustonicDevicePinUnlockV1APIView.as_view(), name='trustonic-device-pinunlock-v1'),
    path('yuppy/config/', views.YuppyConfigurationAPIView.as_view(), name='yuppy-configuration'),

    # Yappy Payment Integration Endpoints
    path('yappy/login/', YappyLoginAPIView.as_view(), name='yappy-login'),
    path('yappy/logout/', YappyLogoutAPIView.as_view(), name='yappy-logout'),
    path('yappy/history/', YappyHistoryAPIView.as_view(), name='yappy-history'),
    path('yappy/history/<str:transaction_id>/', YappyTransactionDetailAPIView.as_view(), name='yappy-transaction-detail'),
    path('yappy/payment-methods/', YappyPaymentMethodsAPIView.as_view(), name='yappy-payment-methods'),
]
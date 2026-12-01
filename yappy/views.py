"""
Yappy DRF API Views.

Exposes REST API endpoints for Yappy authentication and session management.
"""

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from drf_yasg.utils import swagger_auto_schema
import logging

from customer.permissions import IsAuthenticatedUser
from .services.auth_service import YappyAuthService
from .serializers import YappyLoginResponseSerializer, YappyErrorResponseSerializer
from .exceptions import YappyBaseException

logger = logging.getLogger(__name__)


class YappyLoginAPIView(APIView):
    """
    POST /api/yappy/login
    Performs Yappy session login using HMAC SHA256 code generated from API_KEY + Current Date signed with SECRET_KEY.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Yappy Session Login",
        operation_description="Generates HMAC SHA256 code and retrieves active Yappy session token.",
        responses={
            200: YappyLoginResponseSerializer,
            401: YappyErrorResponseSerializer,
            500: YappyErrorResponseSerializer
        },
        tags=["Yappy Authentication"]
    )
    def post(self, request):
        logger.info("[YappyLoginAPIView] User initiated Yappy login request.")
        service = YappyAuthService()
        try:
            result = service.login()
            return Response(
                {
                    "success": True,
                    "token": result.get("token"),
                    "message": result.get("message", "Login successful")
                },
                status=status.HTTP_200_OK
            )
        except YappyBaseException as exc:
            logger.error(f"[YappyLoginAPIView] Known Yappy Exception: {exc.message} ({exc.code})")
            return Response(
                {
                    "success": False,
                    "error": exc.message,
                    "code": exc.code
                },
                status=exc.status_code
            )
        except Exception as exc:
            logger.exception("[YappyLoginAPIView] Unexpected internal error during Yappy login")
            return Response(
                {
                    "success": False,
                    "error": str(exc),
                    "code": "YP-9999"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class YappyLogoutAPIView(APIView):
    """
    POST /api/yappy/logout
    Clears cached Yappy session token.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Yappy Session Logout",
        operation_description="Clears cached Yappy session token.",
        responses={200: "Logout successful"},
        tags=["Yappy Authentication"]
    )
    def post(self, request):
        service = YappyAuthService()
        result = service.logout()
        return Response(result, status=status.HTTP_200_OK)

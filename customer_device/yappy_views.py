from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi
import logging

from customer.permissions import IsAuthenticatedUser
from .yappy_service import (
    YappyAuthService,
    YappyMovementService,
    YappyCollectionService,
    map_yappy_error
)

logger = logging.getLogger(__name__)


class YappyLoginAPIView(APIView):
    """
    POST /api/yappy/login
    Performs Yappy session login using HMAC SHA256 code generated from API_KEY + Date signed with SECRET_KEY.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Yappy Session Login",
        operation_description="Generates HMAC SHA256 signature code and logs in to Yappy Session API.",
        responses={200: "Login successful", 400: "Bad Request", 401: "Auth Error"},
        tags=["Yappy Payment Integration"]
    )
    def post(self, request):
        service = YappyAuthService()
        result = service.login()

        if result.get("success"):
            return Response(result, status=status.HTTP_200_OK)
        return Response(result, status=status.HTTP_400_BAD_REQUEST)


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
        tags=["Yappy Payment Integration"]
    )
    def post(self, request):
        service = YappyAuthService()
        result = service.logout()
        return Response(result, status=status.HTTP_200_OK)


class YappyHistoryAPIView(APIView):
    """
    POST /api/yappy/history
    Retrieves Yappy transaction history.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Get Yappy Transaction History",
        operation_description="Retrieves list of Yappy transactions filtered by date, status, or search query.",
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                "startDate": openapi.Schema(type=openapi.TYPE_STRING, example="2025-01-01"),
                "endDate": openapi.Schema(type=openapi.TYPE_STRING, example="2025-12-31"),
                "status": openapi.Schema(type=openapi.TYPE_STRING, example="SUCCESS"),
                "limit": openapi.Schema(type=openapi.TYPE_INTEGER, example=50)
            }
        ),
        responses={200: "Transaction History Data", 400: "Bad Request"},
        tags=["Yappy Payment Integration"]
    )
    def post(self, request):
        start_date = request.data.get("startDate")
        end_date = request.data.get("endDate")
        trx_status = request.data.get("status")
        limit = request.data.get("limit", 50)

        service = YappyMovementService()
        result = service.getHistory(start_date=start_date, end_date=end_date, status=trx_status, limit=limit)

        if result.get("success"):
            return Response(result.get("data", {}), status=status.HTTP_200_OK)
        return Response(result, status=status.HTTP_400_BAD_REQUEST)


class YappyTransactionDetailAPIView(APIView):
    """
    GET /api/yappy/history/{transactionId}
    Retrieves specific transaction detail by transactionId.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Get Yappy Transaction Details",
        operation_description="Retrieves specific transaction record by transactionId.",
        responses={200: "Transaction Detail Data", 404: "Not Found"},
        tags=["Yappy Payment Integration"]
    )
    def get(self, request, transaction_id=None):
        trx_id = transaction_id or request.query_params.get("transactionId")
        if not trx_id:
            return Response({"error": "transactionId is required"}, status=status.HTTP_400_BAD_REQUEST)

        service = YappyMovementService()
        result = service.getTransaction(trx_id)

        if result.get("success"):
            return Response(result.get("data", {}), status=status.HTTP_200_OK)
        return Response(result, status=status.HTTP_404_NOT_FOUND)


class YappyPaymentMethodsAPIView(APIView):
    """
    GET /api/yappy/payment-methods
    Retrieves available Yappy payment & collection methods.
    """
    permission_classes = [IsAuthenticatedUser]

    @swagger_auto_schema(
        operation_summary="Get Yappy Payment Methods",
        operation_description="Retrieves active Yappy collection and payment methods.",
        responses={200: "Payment Methods Data"},
        tags=["Yappy Payment Integration"]
    )
    def get(self, request):
        service = YappyCollectionService()
        result = service.getCollectionMethods()
        return Response(result.get("data", {}), status=status.HTTP_200_OK)

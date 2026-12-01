"""
Yappy DRF Serializers.

Validates inputs and formats API response schemas for Yappy endpoints.
"""

from rest_framework import serializers


class YappyLoginResponseSerializer(serializers.Serializer):
    """Serializer for successful Yappy login API response."""
    success = serializers.BooleanField(default=True)
    token = serializers.CharField(help_text="Active Yappy session Bearer token")
    message = serializers.CharField(default="Login successful")
    exec_time_ms = serializers.FloatField(required=False, help_text="Request execution time in ms")


class YappyErrorResponseSerializer(serializers.Serializer):
    """Serializer for Yappy error responses."""
    success = serializers.BooleanField(default=False)
    error = serializers.CharField(help_text="Human-readable error description")
    code = serializers.CharField(help_text="Yappy Error Code (e.g., YP-0006)")

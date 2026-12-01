"""
Yappy Auth Service Layer.

Provides clean business logic and service methods for Yappy authentication (login, logout, token refresh).
"""

import logging
from typing import Dict, Any
from ..utils.api_client import YappyApiClient
from ..utils.token_manager import YappyTokenManager

logger = logging.getLogger(__name__)


class YappyAuthService:
    """
    Service class providing authentication methods for Yappy integration.
    """

    def __init__(self):
        self.api_client = YappyApiClient()
        self.token_manager = YappyTokenManager()

    def login(self) -> Dict[str, Any]:
        """
        Executes Yappy session login, generating today's HMAC SHA256 code.
        If a valid cached token exists, reuses it without making a new network call.
        """
        cached_token = self.token_manager.get_token()
        if cached_token:
            logger.info("[YappyAuthService] Returning valid cached session token.")
            return {
                "success": True,
                "token": cached_token,
                "message": "Valid session token retrieved from cache",
                "cached": True
            }

        logger.info("[YappyAuthService] Initiating new Yappy Session Login request.")
        return self.api_client.login()

    def logout(self) -> Dict[str, Any]:
        """
        Clears the cached Yappy session token.
        """
        self.token_manager.clear()
        logger.info("[YappyAuthService] Session token invalidated successfully.")
        return {
            "success": True,
            "message": "Logout successful. Yappy session token cleared."
        }

    def refreshToken(self) -> Dict[str, Any]:
        """
        Forces token cache invalidation and generates a new Yappy login token.
        """
        logger.info("[YappyAuthService] Refreshing Yappy session token...")
        self.token_manager.clear()
        return self.api_client.login()

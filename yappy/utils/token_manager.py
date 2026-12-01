"""
Yappy Token Manager Utility.

Caches, validates, and manages the lifecycle of Yappy API session tokens.
"""

import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class YappyTokenManager:
    """
    Singleton class for managing Yappy session token storage, expiration checks, and token reuse.
    """
    _instance: Optional["YappyTokenManager"] = None

    def __new__(cls) -> "YappyTokenManager":
        if cls._instance is None:
            cls._instance = super(YappyTokenManager, cls).__new__(cls)
            cls._instance._token = None
            cls._instance._expires_at = 0
        return cls._instance

    def set_token(self, token: str, expires_in_seconds: int = 3600) -> None:
        """
        Saves the session token and computes its expiration timestamp with a 60-second buffer.
        """
        self._token = token
        # Subtract 60s buffer to prevent edge-case expiration during HTTP transmission
        self._expires_at = time.time() + expires_in_seconds - 60
        logger.info(f"[YappyTokenManager] Token saved successfully. Expiration set for {expires_in_seconds}s from now.")

    def get_token(self) -> Optional[str]:
        """
        Returns the active session token if present and valid; returns None if expired or missing.
        """
        if self._token and time.time() < self._expires_at:
            logger.debug("[YappyTokenManager] Reusing valid cached session token.")
            return self._token

        if self._token:
            logger.info("[YappyTokenManager] Cached session token expired.")
            self.clear()

        return None

    def clear(self) -> None:
        """
        Clears cached token and resets expiration timestamp.
        """
        self._token = None
        self._expires_at = 0
        logger.info("[YappyTokenManager] Token cache cleared.")

"""
HMAC SHA256 Hash Generator Utility.

Generates the login signature hash required by Yappy Session Login (POST /v1/session/login).
Algorithm:
  Input String = API_KEY + Current Date (YYYY-MM-DD)
  Secret = SECRET_KEY
  Result = HMAC-SHA256 hex string
"""

import hmac
import hashlib
import datetime
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class YappyHashGenerator:
    """
    Utility class for creating cryptographic HMAC SHA256 hashes for Yappy authentication.
    """

    @staticmethod
    def generate_login_hash(api_key: str, secret_key: str, date_str: Optional[str] = None) -> str:
        """
        Generates the HMAC SHA256 hex digest for Yappy login authentication.

        :param api_key: Yappy Merchant API Key
        :param secret_key: Yappy Secret Key
        :param date_str: Optional date string in format YYYY-MM-DD (defaults to UTC today)
        :return: Hexadecimal hash string
        """
        if not api_key or not secret_key:
            raise ValueError("Both api_key and secret_key are required to generate Yappy login hash")

        if not date_str:
            # Panama timezone is UTC-5
            panama_tz = datetime.timezone(datetime.timedelta(hours=-5))
            date_str = datetime.datetime.now(panama_tz).strftime("%Y-%m-%d")

        input_str = f"{api_key}{date_str}"
        logger.info(f"[YappyHashGenerator] Constructing HMAC input string: '{input_str}' (Date: {date_str})")

        hmac_obj = hmac.new(
            secret_key.encode("utf-8"),
            input_str.encode("utf-8"),
            hashlib.sha256
        )
        login_hash = hmac_obj.hexdigest()
        logger.debug(f"[YappyHashGenerator] Generated HMAC SHA256 hash digest: {login_hash}")
        return login_hash

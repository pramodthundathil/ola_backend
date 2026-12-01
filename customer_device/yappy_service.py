import hmac
import hashlib
import time
import datetime
import requests
import logging
from typing import Dict, Any, Optional
from django.conf import settings
from .models import YuppyConfiguration

logger = logging.getLogger(__name__)

# Yappy Error Code Mappings
YAPPY_ERROR_CODES: Dict[str, str] = {
    "YP-0000": "Transaction / Operation Successful",
    "YP-0001": "No Data Found for the Given Query",
    "YP-0002": "Yappy Internal Server Error",
    "YP-0006": "Session Authentication Failed",
    "YP-0008": "Missing Required Headers in Request",
    "YP-0010": "Invalid Input Parameters Provided",
    "YP-0039": "Too Many Aliases Configured",
    "YP-0040": "Invalid Query Limit Parameter",
    "YP-9999": "Operation Timed Out"
}

def map_yappy_error(code: str, default_msg: str = "Unknown Error") -> str:
    return YAPPY_ERROR_CODES.get(code, f"{default_msg} (Code: {code})")


class YappyHashGenerator:
    """
    Utility class for generating HMAC SHA256 hashes required for Yappy Session Authentication.
    Algorithm:
      Input String = API_KEY + CurrentDate (YYYY-MM-DD)
      Secret = SECRET_KEY
      Output = HMAC SHA256 hex string
    """

    @staticmethod
    def generate_login_hash(api_key: str, secret_key: str, date_str: Optional[str] = None) -> str:
        if not date_str:
            # Panama timezone is UTC-5
            panama_tz = datetime.timezone(datetime.timedelta(hours=-5))
            date_str = datetime.datetime.now(panama_tz).strftime("%Y-%m-%d")

        input_str = f"{api_key}{date_str}"
        logger.info(f"[YappyHashGenerator] HMAC Input string: '{input_str}' (Date: {date_str})")

        hmac_obj = hmac.new(
            secret_key.encode('utf-8'),
            input_str.encode('utf-8'),
            hashlib.sha256
        )
        login_hash = hmac_obj.hexdigest()
        logger.info(f"[YappyHashGenerator] Generated HMAC SHA256 code: {login_hash}")
        return login_hash


class YappyTokenManager:
    """
    Manages session token caching, expiration, and automatic re-authentication.
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(YappyTokenManager, cls).__new__(cls)
            cls._instance.token = None
            cls._instance.expires_at = 0
        return cls._instance

    def set_token(self, token: str, expires_in_seconds: int = 3600):
        self.token = token
        self.expires_at = time.time() + expires_in_seconds - 60  # 60s buffer
        logger.info(f"[YappyTokenManager] Session token set successfully. Expires in {expires_in_seconds}s")

    def get_token(self) -> Optional[str]:
        if self.token and time.time() < self.expires_at:
            return self.token
        return None

    def clear(self):
        self.token = None
        self.expires_at = 0
        logger.info("[YappyTokenManager] Token cache cleared.")


class YappyApiClient:
    """
    Reusable HTTP Client for communicating with the Yappy Server API.
    Handles Authorization header injection and automatic single-retry on 401/403 auth errors.
    """

    def __init__(self, base_url: str = None):
        self.custom_base_url = base_url
        self.token_manager = YappyTokenManager()

    def get_credentials(self) -> Dict[str, str]:
        """
        Retrieves credentials from DB (YuppyConfiguration) or Django settings.
        """
        if self.custom_base_url:
            base_url = self.custom_base_url
        else:
            config = YuppyConfiguration.objects.filter(is_active=True).order_by('-created_at').first()
            if config and config.base_url:
                base_url = config.base_url
            else:
                base_url = getattr(settings, 'YAPPY_BASE_URL', 'https://api-comecom-uat.yappycloud.com')

        config = YuppyConfiguration.objects.filter(is_active=True).order_by('-created_at').first()
        if config:
            return {
                "base_url": (base_url or "https://api-comecom-uat.yappycloud.com").rstrip("/"),
                "api_key": config.api_key,
                "secret_key": config.clave_secreta,
                "seed_code": config.codigo_semilla
            }

        return {
            "base_url": getattr(settings, 'YAPPY_BASE_URL', 'https://api-comecom-uat.yappycloud.com').rstrip("/"),
            "api_key": getattr(settings, 'YAPPY_API_KEY', 'WLSZJ-08492400'),
            "secret_key": getattr(settings, 'YAPPY_SECRET_KEY', 'WVBfMUM2MUI1NTQtMzlBQi0zNDNFLTk1NDQtNEI5MjA4RkVDQjU2'),
            "seed_code": getattr(settings, 'YAPPY_SEED_CODE', 'XHGUS-20144086')
        }

    def login(self) -> Dict[str, Any]:
        """
        Performs session login:
          POST /v1/session/login
          Body: { "body": { "code": "generated_hash" } }
        """
        creds = self.get_credentials()
        login_hash = YappyHashGenerator.generate_login_hash(creds["api_key"], creds["secret_key"])

        url = f"{creds['base_url']}/v1/session/login"
        payload = {
            "body": {
                "code": login_hash
            }
        }

        headers = {
            "Content-Type": "application/json",
            "X-API-KEY": creds["api_key"],
            "X-SEED-CODE": creds["seed_code"],
            "X-SECRET-KEY": creds["secret_key"]
        }

        start_time = time.time()
        logger.info(f"[YappyApiClient] Request POST {url}")

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=12)
            exec_time = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[YappyApiClient] Response {resp.status_code} in {exec_time}ms")

            if resp.ok:
                try:
                    data = resp.json()
                    token = data.get("body", {}).get("token") or data.get("token") or data.get("accessToken")
                    if token:
                        self.token_manager.set_token(token, 3600)
                    return {"success": True, "data": data, "token": token, "hash": login_hash}
                except Exception as e:
                    return {"success": False, "error": f"Invalid JSON response: {resp.text}", "code": "YP-0002", "hash": login_hash}
            elif resp.status_code in [401, 403]:
                return {
                    "success": False,
                    "code": "YP-0006",
                    "hash": login_hash,
                    "error": f"Authentication Failed (HTTP {resp.status_code}): The API Key, Secret Key, or Seed Code is not activated on Yappy UAT server ({creds['base_url']}). Please verify merchant credentials with Banco General."
                }
            else:
                try:
                    err_json = resp.json()
                    msg = map_yappy_error(err_json.get("code", ""), err_json.get("message", "Session Login Failed"))
                    return {"success": False, "error": msg, "code": err_json.get("code", "YP-0006"), "hash": login_hash}
                except Exception:
                    return {
                        "success": False,
                        "error": f"Yappy Login returned status {resp.status_code}: {resp.text}",
                        "code": "YP-0006",
                        "hash": login_hash
                    }

        except Exception as e:
            exec_time = round((time.time() - start_time) * 1000, 2)
            logger.exception(f"[YappyApiClient] Login exception after {exec_time}ms: {e}")
            return {
                "success": False,
                "error": f"Failed to connect to Yappy server: {str(e)}",
                "code": "YP-9999",
                "hash": login_hash
            }

    def request(self, method: str, endpoint: str, json_body: Dict[str, Any] = None, params: Dict[str, Any] = None, retry: bool = True) -> Dict[str, Any]:
        """
        Generic HTTP request method with automatic Bearer token injection & single 401/403 re-login retry.
        """
        token = self.token_manager.get_token()
        if not token:
            login_res = self.login()
            token = login_res.get("token")

        creds = self.get_credentials()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-API-KEY": creds["api_key"],
            "X-SEED-CODE": creds["seed_code"]
        }

        url = f"{creds['base_url']}/{endpoint.lstrip('/')}"
        start_time = time.time()
        logger.info(f"[YappyApiClient] Request {method.upper()} {url} - Params: {params}")

        try:
            resp = requests.request(method=method, url=url, json=json_body, params=params, headers=headers, timeout=12)
            exec_time = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[YappyApiClient] Response {resp.status_code} in {exec_time}ms")

            if resp.status_code in [401, 403] and retry:
                logger.warning("[YappyApiClient] 401/403 returned, clearing token and retrying login...")
                self.token_manager.clear()
                self.login()
                return self.request(method, endpoint, json_body=json_body, params=params, retry=False)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                code = res_data.get("code", f"HTTP_{resp.status_code}")
                msg = map_yappy_error(code, res_data.get("message", "API Request Failed"))
                return {"success": False, "error": msg, "code": code, "data": res_data}

        except Exception as e:
            exec_time = round((time.time() - start_time) * 1000, 2)
            logger.exception(f"[YappyApiClient] Request error after {exec_time}ms: {e}")
            return {"success": False, "error": str(e), "code": "YP-9999"}


class YappyAuthService:
    """Service class for Yappy Authentication operations."""
    
    def __init__(self):
        self.client = YappyApiClient()

    def login(self) -> Dict[str, Any]:
        return self.client.login()

    def logout(self) -> Dict[str, Any]:
        token_mgr = YappyTokenManager()
        token_mgr.clear()
        return {"success": True, "message": "Successfully logged out from Yappy session"}

    def refreshToken(self) -> Dict[str, Any]:
        token_mgr = YappyTokenManager()
        token_mgr.clear()
        return self.login()


class YappyMovementService:
    """Service class for Yappy Movements & Transaction History."""

    def __init__(self):
        self.client = YappyApiClient()

    def getHistory(self, start_date: str = None, end_date: str = None, status: str = None, limit: int = 50) -> Dict[str, Any]:
        """
        Retrieves transaction history directly from Yappy API.
        """
        params = {"limit": limit}
        if start_date:
            params["startDate"] = start_date
        if end_date:
            params["endDate"] = end_date
        if status:
            params["status"] = status

        return self.client.request("POST", "/v1/movement/history", json_body=params)

    def getTransaction(self, transaction_id: str) -> Dict[str, Any]:
        """
        Retrieves specific transaction details by ID directly from Yappy API.
        """
        return self.client.request("GET", f"/v1/movement/history/{transaction_id}")


class YappyCollectionService:
    """Service class for Yappy Collection Methods & Payment Options."""

    def __init__(self):
        self.client = YappyApiClient()

    def getCollectionMethods(self) -> Dict[str, Any]:
        """
        Retrieves available collection methods directly from Yappy API.
        """
        return self.client.request("GET", "/v1/collection/methods")

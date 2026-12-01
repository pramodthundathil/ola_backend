"""
Yappy HTTP API Client.

Handles HTTP communication with Yappy API server, header management, Bearer token auto-injection,
granular error handling, sanitized logging, and transient network failure retry logic.
"""

import os
import time
import requests
import logging
from typing import Dict, Any, Optional
from dotenv import load_dotenv

from .hash_generator import YappyHashGenerator
from .token_manager import YappyTokenManager
from ..exceptions import (
    raise_for_yappy_code,
    YappySessionFailedException,
    YappyTimeoutException,
    YappyServerErrorException,
    YappyBaseException,
    YappyInvalidParametersException
)

load_dotenv()
logger = logging.getLogger(__name__)


class YappyApiClient:
    """
    Production-ready reusable API Client for Yappy Gateway.
    """

    def __init__(self):
        self.token_manager = YappyTokenManager()

    def get_credentials(self) -> Dict[str, str]:
        """Reads credentials dynamically from DB or environment variables."""
        try:
            from customer_device.models import YuppyConfiguration
            config = YuppyConfiguration.objects.filter(is_active=True).order_by('-created_at').first()
            if config:
                return {
                    "base_url": (config.base_url or os.getenv("YAPPY_BASE_URL", "https://api-comecom-uat.yappycloud.com")).rstrip("/"),
                    "api_key": config.api_key or os.getenv("YAPPY_API_KEY", "WLSZJ-08492400"),
                    "secret_key": config.clave_secreta or os.getenv("YAPPY_SECRET_KEY", "WVBfMUM2MUI1NTQtMzlBQi0zNDNFLTk1NDQtNEI5MjA4RkVDQjU2"),
                    "seed_code": config.codigo_semilla or os.getenv("YAPPY_SEED_CODE", "XHGUS-20144086")
                }
        except Exception:
            pass

        return {
            "base_url": os.getenv("YAPPY_BASE_URL", "https://api-comecom-uat.yappycloud.com").rstrip("/"),
            "api_key": os.getenv("YAPPY_API_KEY", "WLSZJ-08492400"),
            "secret_key": os.getenv("YAPPY_SECRET_KEY", "WVBfMUM2MUI1NTQtMzlBQi0zNDNFLTk1NDQtNEI5MjA4RkVDQjU2"),
            "seed_code": os.getenv("YAPPY_SEED_CODE", "XHGUS-20144086")
        }

    def _sanitize_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Sanitizes sensitive secret keys and tokens for logging."""
        sanitized = headers.copy()
        if "Authorization" in sanitized:
            sanitized["Authorization"] = "Bearer [REDACTED]"
        if "X-SECRET-KEY" in sanitized:
            sanitized["X-SECRET-KEY"] = "[REDACTED]"
        return sanitized

    def login(self, max_retries: int = 2) -> Dict[str, Any]:
        """
        Executes POST /v1/session/login.
        Input hash code: API_KEY + YYYY-MM-DD HMAC SHA256 signed with SECRET_KEY.
        Body: { "body": { "code": "<hash>" } }
        Headers: Content-Type, X-API-KEY, X-SEED-CODE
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
            "X-SEED-CODE": creds["seed_code"]
        }

        for attempt in range(1, max_retries + 1):
            start_time = time.time()
            logger.info(f"[YappyApiClient] Attempt {attempt}/{max_retries} - POST {url}")
            logger.info(f"[YappyApiClient] Headers: {self._sanitize_headers(headers)}")
            logger.info(f"[YappyApiClient] Body: {payload}")

            try:
                response = requests.post(url, json=payload, headers=headers, timeout=12)
                exec_time = round((time.time() - start_time) * 1000, 2)
                logger.info(f"[YappyApiClient] Response Status: {response.status_code} in {exec_time}ms")
                logger.info(f"[YappyApiClient] Response Body: {response.text[:300]}")

                if response.ok:
                    data = response.json()
                    token = (
                        data.get("body", {}).get("token") or
                        data.get("token") or
                        data.get("accessToken")
                    )

                    if token:
                        expires_in = data.get("body", {}).get("expiresIn", 3600)
                        self.token_manager.set_token(token, expires_in)
                        return {
                            "success": True,
                            "token": token,
                            "message": "Login successful",
                            "data": data,
                            "exec_time_ms": exec_time
                        }

                    raise YappySessionFailedException("Session token missing in Yappy login response")

                # Handle HTTP Status Error codes
                if response.status_code == 400:
                    raise YappyInvalidParametersException(f"Invalid request parameters (HTTP 400): {response.text}")
                elif response.status_code in [401, 403]:
                    raise YappySessionFailedException(f"Authentication Failed (HTTP {response.status_code}): Invalid credentials or seed code.")
                elif response.status_code == 404:
                    raise YappyBaseException(f"Yappy endpoint not found (HTTP 404): {url}", code="YP-0001", status_code=404)
                elif response.status_code >= 500:
                    raise YappyServerErrorException(f"Yappy Internal Server Error (HTTP {response.status_code}): {response.text}")

                try:
                    err_data = response.json()
                    code = err_data.get("code", "YP-0006")
                    msg = err_data.get("message", f"Login failed with status {response.status_code}")
                    raise_for_yappy_code(code, msg)
                except Exception as json_err:
                    if isinstance(json_err, YappyBaseException):
                        raise json_err
                    raise YappySessionFailedException(f"Login API failed ({response.status_code}): {response.text}")

            except requests.exceptions.ConnectionError as conn_err:
                exec_time = round((time.time() - start_time) * 1000, 2)
                logger.error(f"[YappyApiClient] DNS / Connection Error on attempt {attempt}/{max_retries}: {conn_err}")
                if attempt == max_retries:
                    raise YappyBaseException(
                        f"Unable to reach Yappy server at '{creds['base_url']}'. Please verify DNS resolution or set the correct YAPPY_BASE_URL.",
                        code="YP-9999",
                        status_code=503
                    )
                time.sleep(1)

            except requests.exceptions.Timeout:
                exec_time = round((time.time() - start_time) * 1000, 2)
                logger.error(f"[YappyApiClient] Timeout on attempt {attempt}/{max_retries} after {exec_time}ms")
                if attempt == max_retries:
                    raise YappyTimeoutException("Connection to Yappy server timed out after multiple retries.")
                time.sleep(1)

            except requests.exceptions.RequestException as req_err:
                exec_time = round((time.time() - start_time) * 1000, 2)
                logger.error(f"[YappyApiClient] Request error after {exec_time}ms: {req_err}")
                raise YappySessionFailedException(str(req_err))

    def request(
        self,
        method: str,
        endpoint: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        retry: bool = True
    ) -> Dict[str, Any]:
        """
        Executes an HTTP request to Yappy API with Bearer token injection and single 401/403 retry.
        """
        token = self.token_manager.get_token()
        if not token:
            login_res = self.login()
            token = login_res.get("token")

        creds = self.get_credentials()
        url = f"{creds['base_url']}/{endpoint.lstrip('/')}"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-API-KEY": creds["api_key"],
            "X-SEED-CODE": creds["seed_code"]
        }

        start_time = time.time()
        logger.info(f"[YappyApiClient] Request: {method.upper()} {url} | Params: {params}")

        try:
            response = requests.request(
                method=method,
                url=url,
                json=json_body,
                params=params,
                headers=headers,
                timeout=12
            )
            exec_time = round((time.time() - start_time) * 1000, 2)
            logger.info(f"[YappyApiClient] Response: {response.status_code} in {exec_time}ms")

            if response.status_code in [401, 403] and retry:
                logger.warning(f"[YappyApiClient] {response.status_code} received. Clearing token and retrying request...")
                self.token_manager.clear()
                self.login()
                return self.request(method, endpoint, json_body=json_body, params=params, retry=False)

            try:
                res_data = response.json()
            except Exception:
                res_data = {"message": response.text}

            if response.ok:
                return {"success": True, "data": res_data, "exec_time_ms": exec_time}

            code = res_data.get("code", f"HTTP_{response.status_code}")
            msg = res_data.get("message", "API call failed")
            raise_for_yappy_code(code, msg)

        except requests.exceptions.ConnectionError:
            raise YappyBaseException(f"Connection to Yappy server at '{creds['base_url']}' failed.", code="YP-9999", status_code=503)
        except requests.exceptions.Timeout:
            raise YappyTimeoutException()
        except requests.exceptions.RequestException as req_err:
            raise YappyBaseException(str(req_err))

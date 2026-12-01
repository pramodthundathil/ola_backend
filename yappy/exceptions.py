"""
Yappy Custom Exceptions Module.

Maps Yappy API response codes to human-readable custom python exceptions.
"""

from typing import Dict, Optional


class YappyBaseException(Exception):
    """Base exception class for all Yappy integration errors."""
    
    def __init__(self, message: str, code: str = "YP-9999", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class YappySessionFailedException(YappyBaseException):
    """Raised when Yappy HMAC session login authentication fails (YP-0006)."""
    def __init__(self, message: str = "Yappy Session Authentication Failed"):
        super().__init__(message, code="YP-0006", status_code=401)


class YappyNoDataException(YappyBaseException):
    """Raised when no records are returned for a query (YP-0001)."""
    def __init__(self, message: str = "No data found for the requested query"):
        super().__init__(message, code="YP-0001", status_code=404)


class YappyServerErrorException(YappyBaseException):
    """Raised when Yappy server encounters an internal error (YP-0002)."""
    def __init__(self, message: str = "Yappy Internal Server Error"):
        super().__init__(message, code="YP-0002", status_code=500)


class YappyMissingHeadersException(YappyBaseException):
    """Raised when required headers like X-API-KEY or X-SEED-CODE are missing (YP-0008)."""
    def __init__(self, message: str = "Missing required HTTP headers"):
        super().__init__(message, code="YP-0008", status_code=400)


class YappyInvalidParametersException(YappyBaseException):
    """Raised when input parameters sent to Yappy are invalid (YP-0010)."""
    def __init__(self, message: str = "Invalid input parameters provided"):
        super().__init__(message, code="YP-0010", status_code=400)


class YappyTimeoutException(YappyBaseException):
    """Raised when Yappy server request times out (YP-9999)."""
    def __init__(self, message: str = "Yappy API request timed out"):
        super().__init__(message, code="YP-9999", status_code=504)


# Error Code Mapping Table
ERROR_MAP: Dict[str, type] = {
    "YP-0001": YappyNoDataException,
    "YP-0002": YappyServerErrorException,
    "YP-0006": YappySessionFailedException,
    "YP-0008": YappyMissingHeadersException,
    "YP-0010": YappyInvalidParametersException,
    "YP-9999": YappyTimeoutException,
}


def raise_for_yappy_code(code: str, message: Optional[str] = None):
    """
    Utility helper that maps Yappy error codes to specific custom exceptions and raises them.
    """
    exc_cls = ERROR_MAP.get(code, YappyBaseException)
    if message:
        raise exc_cls(message)
    raise exc_cls()

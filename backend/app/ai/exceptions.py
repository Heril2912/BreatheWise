"""
Normalized error definitions for AI Interpretation and Provider Adapters.
"""

from __future__ import annotations


class AIInterpretationError(Exception):
    """Base exception for all AI interpretation and provider errors."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ProviderDisabledError(AIInterpretationError):
    """Raised when the AI provider is administratively disabled."""

    def __init__(self, message: str = "AI interpretation provider is disabled."):
        super().__init__(message, code="PROVIDER_DISABLED")


class ProviderUnavailableError(AIInterpretationError):
    """Raised when connection cannot be established or server is unreachable."""

    def __init__(self, message: str = "AI interpretation provider is unreachable."):
        super().__init__(message, code="PROVIDER_UNAVAILABLE")


class ProviderAuthenticationError(AIInterpretationError):
    """Raised when the API key or token is missing, invalid, or rejected."""

    def __init__(self, message: str = "AI interpretation authentication failed."):
        super().__init__(message, code="AUTHENTICATION_FAILED")


class ProviderTimeoutError(AIInterpretationError):
    """Raised when a request exceeds connect, read, or total budget."""

    def __init__(self, message: str = "AI interpretation request timed out."):
        super().__init__(message, code="REQUEST_TIMEOUT")


class ProviderRateLimitError(AIInterpretationError):
    """Raised when provider returns HTTP 429 or is overloaded/busy."""

    def __init__(self, message: str = "AI interpretation provider is busy or rate limited."):
        super().__init__(message, code="RATE_LIMITED")


class ProviderModelNotFoundError(AIInterpretationError):
    """Raised when the configured model identifier is missing or unavailable."""

    def __init__(self, message: str = "Configured model not found on provider."):
        super().__init__(message, code="MODEL_NOT_FOUND")


class ProviderResponseError(AIInterpretationError):
    """Raised when provider returns a non-success HTTP status or invalid HTTP response."""

    def __init__(self, message: str = "AI provider returned an error response.", code: str = "PROVIDER_ERROR"):
        super().__init__(message, code=code)


class ProviderOutputParseError(AIInterpretationError):
    """Raised when generation is truncated, malformed JSON, or missing required payload structure."""

    def __init__(self, message: str, code: str = "PARSE_ERROR"):
        super().__init__(message, code=code)


class SchemaValidationError(AIInterpretationError):
    """Raised when parsed output violates strict Pydantic domain interpretation contracts."""

    def __init__(self, message: str, code: str = "SCHEMA_VALIDATION_FAILED"):
        super().__init__(message, code=code)

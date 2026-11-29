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


class ProviderBusyError(AIInterpretationError):
    """Raised when local concurrency queue or duplicate in-flight guard rejects a request."""

    def __init__(self, message: str = "AI assistant is busy handling another request. Please try again."):
        super().__init__(message, code="PROVIDER_BUSY")


class ProviderBudgetExceededError(AIInterpretationError):
    """Raised when configured user/household rate limit or daily application budget is reached."""

    def __init__(self, message: str = "AI assistant usage limit reached. Please try again later or use the manual planner."):
        super().__init__(message, code="BUDGET_EXCEEDED")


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


# ---------------------------------------------------------------------------
# Voice & Speech-to-Text Exceptions (Phase 4A.2)
# ---------------------------------------------------------------------------


class SpeechToTextError(Exception):
    """Base exception for audio processing and speech-to-text operations."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code
        self.message = message


class AudioPayloadTooLargeError(SpeechToTextError):
    """Raised when uploaded audio exceeds configured byte limit."""

    def __init__(self, message: str = "Audio upload exceeds maximum permitted file size."):
        super().__init__(message, code="AUDIO_TOO_LARGE")


class AudioDurationExceededError(SpeechToTextError):
    """Raised when audio duration exceeds configured maximum length."""

    def __init__(self, message: str = "Audio duration exceeds maximum permitted length."):
        super().__init__(message, code="AUDIO_DURATION_EXCEEDED")


class UnsupportedAudioFormatError(SpeechToTextError):
    """Raised when declared container or media probe does not match permitted audio formats."""

    def __init__(self, message: str = "Unsupported audio container or codec format."):
        super().__init__(message, code="UNSUPPORTED_AUDIO_FORMAT")


class AudioCorruptError(SpeechToTextError):
    """Raised when ffprobe or ffmpeg fails to decode media because it is corrupt or invalid."""

    def __init__(self, message: str = "Audio file is corrupt or cannot be decoded."):
        super().__init__(message, code="AUDIO_CORRUPT")


class AudioConversionTimeoutError(SpeechToTextError):
    """Raised when audio probe or conversion exceeds timeout."""

    def __init__(self, message: str = "Audio processing timed out."):
        super().__init__(message, code="CONVERSION_TIMEOUT")


class SpeechProviderUnavailableError(SpeechToTextError):
    """Raised when local speech transcription service cannot be reached or is not configured."""

    def __init__(self, message: str = "Local speech transcription service is unavailable."):
        super().__init__(message, code="SPEECH_PROVIDER_UNAVAILABLE")


class SpeechProviderTimeoutError(SpeechToTextError):
    """Raised when speech transcription request times out."""

    def __init__(self, message: str = "Speech transcription request timed out."):
        super().__init__(message, code="SPEECH_PROVIDER_TIMEOUT")


class SpeechProviderBusyError(SpeechToTextError):
    """Raised when backend concurrency or queue capacity is exhausted."""

    def __init__(self, message: str = "Speech transcription service is currently busy. Please retry shortly."):
        super().__init__(message, code="SPEECH_PROVIDER_BUSY")


class SpeechProviderResponseError(SpeechToTextError):
    """Raised when speech transcription provider returns a non-200 or invalid payload."""

    def __init__(self, message: str = "Speech transcription provider returned an invalid response.", code: str = "SPEECH_PROVIDER_ERROR"):
        super().__init__(message, code=code)


# ---------------------------------------------------------------------------
# Text-to-Speech (Kokoro) Exceptions (Phase 5A.3)
# ---------------------------------------------------------------------------


class TextToSpeechError(Exception):
    """Base exception for text-to-speech synthesis operations."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code
        self.message = message


class TTSProviderDisabledError(TextToSpeechError):
    """Raised when Kokoro TTS is administratively disabled."""

    def __init__(self, message: str = "Text-to-speech synthesis is disabled."):
        super().__init__(message, code="TTS_DISABLED")


class TTSProviderUnavailableError(TextToSpeechError):
    """Raised when local Kokoro server cannot be reached or is not ready."""

    def __init__(self, message: str = "Local text-to-speech service is unavailable."):
        super().__init__(message, code="TTS_PROVIDER_UNAVAILABLE")


class TTSProviderTimeoutError(TextToSpeechError):
    """Raised when Kokoro request times out."""

    def __init__(self, message: str = "Text-to-speech synthesis request timed out."):
        super().__init__(message, code="TTS_PROVIDER_TIMEOUT")


class TTSProviderBusyError(TextToSpeechError):
    """Raised when backend concurrency or Kokoro capacity is exhausted."""

    def __init__(self, message: str = "Text-to-speech service is currently busy. Please retry shortly."):
        super().__init__(message, code="TTS_PROVIDER_BUSY")


class TTSProviderResponseError(TextToSpeechError):
    """Raised when Kokoro returns a non-200, invalid, or corrupt audio response."""

    def __init__(self, message: str = "Text-to-speech provider returned an invalid response.", code: str = "TTS_PROVIDER_ERROR"):
        super().__init__(message, code=code)



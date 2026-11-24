"""
Media validation and conversion utilities for local Whisper audio pipeline (Phase 4A.2).

Enforces:
- Byte reading limits with stream chunking (cannot consume unbounded memory or disk).
- Declared container validation + strict ffprobe media inspection.
- Audio normalization to mono, 16 kHz, PCM 16-bit WAV via ffmpeg.
- Executable argument arrays without shell=True.
- Server-generated unique temporary paths, strictly avoiding uploaded filenames in commands.
- Bounded processing time with subprocess timeout handling and process termination.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.ai.exceptions import (
    AudioConversionTimeoutError,
    AudioCorruptError,
    AudioDurationExceededError,
    AudioPayloadTooLargeError,
    UnsupportedAudioFormatError,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

# Permitted container formats from browsers
# Mapped to expected container keywords or codec signatures from ffprobe
SUPPORTED_CONTAINERS: dict[str, set[str]] = {
    "audio/wav": {"wav"},
    "audio/x-wav": {"wav"},
    "audio/wave": {"wav"},
    "audio/webm": {"webm", "matroska"},
    "audio/ogg": {"ogg"},
    "audio/mpeg": {"mp3"},
    "audio/mp3": {"mp3"},
    "audio/m4a": {"mov,mp4,m4a,3gp,3g2,mj2", "m4a", "mp4", "quicktime"},
    "audio/mp4": {"mov,mp4,m4a,3gp,3g2,mj2", "m4a", "mp4", "quicktime"},
    "audio/x-m4a": {"mov,mp4,m4a,3gp,3g2,mj2", "m4a", "mp4", "quicktime"},
}


@dataclass(frozen=True)
class AudioMetadata:
    duration_seconds: float
    format_name: str
    sample_rate: int
    channels: int
    codec_name: str


def get_base_temp_dir() -> Path:
    """
    Resolves the dedicated ignored temporary directory beneath project root or configured dir.
    Guarantees the directory exists.
    """
    configured = Path(settings.WHISPER_TEMP_DIR)
    if not configured.is_absolute():
        # Resolve relative to project root (assuming backend is in <root>/backend)
        # settings.BACKEND_DIR is <root>/backend, so parent is <root>
        from app.core.config import BACKEND_DIR

        project_root = BACKEND_DIR.parent
        resolved = (project_root / configured).resolve()
    else:
        resolved = configured.resolve()

    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def create_request_temp_dir(request_id: str) -> Path:
    """Creates a dedicated isolated subdirectory for a single transcription request."""
    base_dir = get_base_temp_dir()
    req_dir = base_dir / f"req_{request_id}"
    req_dir.mkdir(parents=True, exist_ok=True)
    return req_dir


def cleanup_request_temp_dir(req_dir: Path | None) -> None:
    """Removes the dedicated request temporary directory and all files within it."""
    if req_dir and req_dir.exists():
        try:
            shutil.rmtree(req_dir, ignore_errors=True)
        except Exception as exc:
            logger.warning("Failed to clean temporary directory %s: %s", req_dir, exc)


def cleanup_stale_temp_dirs(max_age_minutes: int | None = None) -> int:
    """
    Performs bounded startup/periodic recovery for stale request directories.
    Only purges subdirectories in the dedicated temporary directory.
    """
    import time

    base_dir = get_base_temp_dir()
    if not base_dir.exists():
        return 0

    threshold_mins = max_age_minutes or settings.WHISPER_CLEANUP_STALE_MINUTES
    now = time.time()
    cutoff = now - (threshold_mins * 60)
    cleaned_count = 0

    try:
        for entry in os.scandir(base_dir):
            if entry.is_dir() and entry.name.startswith("req_"):
                try:
                    stat = entry.stat()
                    if stat.st_mtime < cutoff:
                        shutil.rmtree(entry.path, ignore_errors=True)
                        cleaned_count += 1
                except Exception as exc:
                    logger.debug("Error inspecting/cleaning %s: %s", entry.path, exc)
    except Exception as exc:
        logger.warning(
            "Error running stale temp directory cleanup in %s: %s", base_dir, exc
        )

    return cleaned_count


async def stream_and_save_upload(
    file_obj: BinaryIO,
    dest_path: Path,
    max_bytes: int,
    chunk_size: int = 64 * 1024,
) -> int:
    """
    Streams bytes from an open file or SpooledTemporaryFile to a destination file.
    Strictly enforces max_bytes during stream reading.
    """
    total_bytes = 0
    with open(dest_path, "wb") as out_f:
        while True:
            # Yield control so event loop remains responsive
            await asyncio.sleep(0)
            chunk = file_obj.read(chunk_size)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                # Close and remove partially written file
                out_f.close()
                if dest_path.exists():
                    dest_path.unlink(missing_ok=True)
                raise AudioPayloadTooLargeError(
                    f"Uploaded audio payload exceeds limit of {max_bytes} bytes."
                )
            out_f.write(chunk)
    return total_bytes


async def probe_audio(
    file_path: Path,
    declared_content_type: str | None,
    timeout_seconds: float,
) -> AudioMetadata:
    """
    Inspects media using ffprobe via subprocess.
    Verifies actual format against declared content type and ensures duration is valid.
    """
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout_seconds
            )
        except TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            raise AudioConversionTimeoutError("ffprobe media inspection timed out.")
    except FileNotFoundError:
        logger.error("ffprobe executable not found on system PATH.")
        raise AudioCorruptError("Audio inspection tool (ffprobe) is not installed.")

    if proc.returncode != 0:
        logger.warning(
            "ffprobe failed with code %s: %s",
            proc.returncode,
            stderr.decode("utf-8", "replace"),
        )
        raise AudioCorruptError("Audio file could not be parsed or is corrupted.")

    try:
        data = json.loads(stdout.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        raise AudioCorruptError("Invalid metadata returned by audio inspection tool.")

    fmt = data.get("format", {})
    streams = data.get("streams", [])
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if not audio_streams:
        raise UnsupportedAudioFormatError(
            "Uploaded media contains no valid audio streams."
        )

    first_audio = audio_streams[0]
    format_name = fmt.get("format_name", "")
    codec_name = first_audio.get("codec_name", "")

    # Duration check from format or stream
    raw_duration = fmt.get("duration") or first_audio.get("duration")
    duration_seconds: float | None = None

    if raw_duration is not None and str(raw_duration).strip().upper() != "N/A":
        try:
            duration_seconds = float(raw_duration)
        except (ValueError, TypeError):
            duration_seconds = None

    # Browser MediaRecorder WebM/Opus streaming chunks frequently omit duration in container headers.
    # Fall back to decoding/packet duration via ffprobe if duration is missing or N/A.
    if duration_seconds is None or duration_seconds <= 0.0:
        logger.info("Header duration missing ('%s'); measuring packet duration for %s", raw_duration, file_path)
        packet_probe_cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ]
        try:
            p_proc = await asyncio.create_subprocess_exec(
                *packet_probe_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            p_stdout, _ = await asyncio.wait_for(
                p_proc.communicate(), timeout=timeout_seconds
            )
            p_text = p_stdout.decode("utf-8", "replace").strip()
            if p_text and p_text.upper() != "N/A":
                duration_seconds = float(p_text)
        except Exception as p_exc:
            logger.debug("Packet duration probe failed: %s", p_exc)

    # If still undetermined, convert audio first or allow normalization to verify playable frames
    # but check if duration can be verified after 16k normalization
    if duration_seconds is None or duration_seconds <= 0.0:
        # We will allow probe_audio to return 0.0 if raw duration was N/A,
        # but let convert_to_wav16k measure exact WAV duration.
        duration_seconds = 0.0

    # Validate container matches declared type if declared
    if declared_content_type:
        clean_declared = declared_content_type.split(";")[0].strip().lower()
        if clean_declared in SUPPORTED_CONTAINERS:
            allowed_formats = SUPPORTED_CONTAINERS[clean_declared]
            matched = any(
                allowed in format_name.split(",") or allowed == codec_name
                for allowed in allowed_formats
            )
            if not matched:
                logger.warning(
                    "Mismatched audio container: declared=%s, actual_format=%s, codec=%s",
                    declared_content_type,
                    format_name,
                    codec_name,
                )
                raise UnsupportedAudioFormatError(
                    f"Declared content type '{declared_content_type}' does not match actual audio format '{format_name}'."
                )

    sample_rate = int(first_audio.get("sample_rate", 0))
    channels = int(first_audio.get("channels", 1))

    return AudioMetadata(
        duration_seconds=duration_seconds,
        format_name=format_name,
        sample_rate=sample_rate,
        channels=channels,
        codec_name=codec_name,
    )


async def convert_to_wav16k(
    input_path: Path,
    output_path: Path,
    timeout_seconds: float,
) -> float:
    """
    Normalizes audio into 16 kHz mono 16-bit PCM WAV using ffmpeg.
    Uses safe argument array without shell execution.
    Handles timeouts and process reaping.
    Returns exact duration in seconds from the normalized WAV.
    """
    cmd = [
        "ffmpeg",
        "-y",  # Overwrite output if exists
        "-v",
        "error",
        "-i",
        str(input_path),
        "-ar",
        "16000",  # 16 kHz sample rate
        "-ac",
        "1",  # 1 channel (mono)
        "-c:a",
        "pcm_s16le",  # PCM 16-bit little-endian
        str(output_path),
    ]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout_seconds
            )
        except TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            raise AudioConversionTimeoutError("ffmpeg audio normalization timed out.")
    except FileNotFoundError:
        logger.error("ffmpeg executable not found on system PATH.")
        raise AudioCorruptError("Audio conversion tool (ffmpeg) is not installed.")

    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", "replace")
        logger.warning(
            "ffmpeg conversion failed with code %s: %s", proc.returncode, err_msg
        )
        raise AudioCorruptError(f"Failed to normalize audio: {err_msg[:200]}")

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise AudioCorruptError(
            "Converted audio WAV file was not generated or is empty."
        )

    # Compute exact duration from 16kHz mono 16-bit PCM WAV
    # 16000 samples/sec * 1 channel * 2 bytes/sample = 32,000 bytes/sec of PCM audio
    import wave

    try:
        with wave.open(str(output_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            wav_duration = frames / float(rate) if rate > 0 else 0.0
    except Exception as exc:
        logger.warning("Error reading converted WAV header: %s", exc)
        raise AudioCorruptError("Generated WAV file header is invalid.") from exc

    if wav_duration <= 0.0:
        raise AudioCorruptError("Audio duration must be greater than 0 seconds.")

    if wav_duration > settings.WHISPER_MAX_AUDIO_DURATION_SECONDS:
        raise AudioDurationExceededError(
            f"Audio duration of {wav_duration:.1f}s exceeds maximum allowed duration of {settings.WHISPER_MAX_AUDIO_DURATION_SECONDS:.1f}s."
        )

    return wav_duration

"""Whisper speech recognition service using faster-whisper."""

import os
import subprocess
import asyncio
from pathlib import Path
from difflib import SequenceMatcher
from config import WHISPER_MODEL_SIZE, WHISPER_DEVICE, WHISPER_COMPUTE_TYPE, VIDEOS_DIR

_model = None


def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel(
            WHISPER_MODEL_SIZE,
            device=WHISPER_DEVICE,
            compute_type=WHISPER_COMPUTE_TYPE,
        )
    return _model


async def transcribe_audio(audio_path: str, language: str = None) -> dict:
    """Transcribe an audio file. Returns dict with text, language, segments."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _transcribe_sync, audio_path, language)


def _transcribe_sync(audio_path: str, language: str = None) -> dict:
    model = get_model()
    kwargs = {}
    if language:
        kwargs["language"] = language
    segments, info = model.transcribe(audio_path, beam_size=5, **kwargs)
    segments_list = []
    full_text = []
    for segment in segments:
        segments_list.append({
            "start": segment.start,
            "end": segment.end,
            "text": segment.text.strip(),
        })
        full_text.append(segment.text.strip())

    return {
        "text": " ".join(full_text),
        "language": info.language,
        "language_probability": info.language_probability,
        "duration": info.duration,
        "segments": segments_list,
    }


async def extract_audio_from_video(video_path: str, output_audio_path: str) -> bool:
    """Extract audio from video file using FFmpeg."""
    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-i", video_path, "-vn", "-acodec", "pcm_s16le",
            "-ar", "16000", "-ac", "1", "-y", output_audio_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate()
        return process.returncode == 0
    except Exception as e:
        print(f"FFmpeg error: {e}")
        return False


def compute_similarity(text1: str, text2: str) -> dict:
    """Compare two texts and return similarity metrics."""
    if not text1 or not text2:
        return {"similarity": 0.0, "matched": [], "missed": [], "extra": []}

    # Normalize texts
    t1 = text1.strip().lower()
    t2 = text2.strip().lower()

    # Overall similarity ratio
    ratio = SequenceMatcher(None, t1, t2).ratio()

    # Word-level comparison
    words_ref = t2.split()
    words_child = t1.split()

    ref_set = set(words_ref)
    child_set = set(words_child)

    matched = list(ref_set & child_set)
    missed = list(ref_set - child_set)
    extra = list(child_set - ref_set)

    return {
        "similarity": round(ratio * 100, 1),
        "matched_count": len(matched),
        "total_ref_words": len(words_ref),
        "missed": missed[:50],  # Limit output
        "extra": extra[:50],
    }

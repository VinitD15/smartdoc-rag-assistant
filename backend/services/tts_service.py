
import asyncio
import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)

AUDIO_DIR = Path("static") / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

_MODEL_PATH  = Path("kokoro-v1.0.onnx")
_VOICES_PATH = Path("voices-v1.0.bin")

SAMPLE_RATE     = 24000
SPEECH_SPEED    = 1.05
MAX_CHUNK_CHARS = 450
SILENCE_BETWEEN = 0.45
SILENCE_SAME    = 0.25

TTS_MAX_RETRIES     = 3
TTS_RETRY_DELAY_S   = 1.5
TTS_SEGMENT_TIMEOUT = 40


# OPTIONAL IMPORTS

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False
    logger.warning("soundfile not installed → pip install soundfile")

try:
    from kokoro_onnx import Kokoro as _KokoroClass
    if _MODEL_PATH.exists() and _VOICES_PATH.exists():
        KOKORO_AVAILABLE = True
    else:
        KOKORO_AVAILABLE = False
        missing = []
        if not _MODEL_PATH.exists():  missing.append(str(_MODEL_PATH.absolute()))
        if not _VOICES_PATH.exists(): missing.append(str(_VOICES_PATH.absolute()))
        logger.warning(
            "kokoro-onnx installed but model files missing:\n"
            + "\n".join(f"  ✗ {p}" for p in missing)
        )
except ImportError:
    KOKORO_AVAILABLE = False

try:
    import edge_tts
    EDGE_TTS_AVAILABLE = True
except ImportError:
    EDGE_TTS_AVAILABLE = False

try:
    from moviepy.editor import AudioFileClip, concatenate_audioclips
    MOVIEPY_AVAILABLE = True
except ImportError:
    MOVIEPY_AVAILABLE = False

try:
    from pydub import AudioSegment  # noqa: F401
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False


# VOICE PAIR CONFIGURATIONS

VOICE_PAIRS: Dict[str, Dict] = {
    "american": {
        "kokoro_h1": "af_bella",
        "kokoro_h2": "am_michael",
        "edge_h1":   "en-US-JennyNeural",
        "edge_h2":   "en-US-GuyNeural",
        "prefer_edge": False,
        "label":     "🇺🇸 American",
    },
    "british": {
        "kokoro_h1": "bf_emma",
        "kokoro_h2": "bm_george",
        "edge_h1":   "en-GB-SoniaNeural",
        "edge_h2":   "en-GB-RyanNeural",
        "prefer_edge": False,
        "label":     "🇬🇧 British",
    },
    "indian": {
        "kokoro_h1": "af_bella",
        "kokoro_h2": "am_michael",
        "edge_h1":   "en-IN-NeerjaExpressiveNeural",
        "edge_h2":   "en-IN-PrabhatNeural",
        "prefer_edge": True,
        "label":     "🇮🇳 Indian English",
    },
    "australian": {
        "kokoro_h1": "af_bella",
        "kokoro_h2": "am_michael",
        "edge_h1":   "en-AU-NatashaNeural",
        "edge_h2":   "en-AU-WilliamNeural",
        "prefer_edge": True,
        "label":     "🇦🇺 Australian",
    },
}

KOKORO_VOICES = {
    "host1": {
        "default":      "af_bella",
        "professional": "af_sarah",
        "energetic":    "af_sky",
        "heart":        "af_heart",
        "nova":         "af_bella",
        "alloy":        "af_sarah",
        "shimmer":      "af_nova",
        "british":      "bf_emma",
    },
    "host2": {
        "default":      "am_michael",
        "professional": "am_eric",
        "energetic":    "am_liam",
        "british":      "bm_george",
        "nova":         "am_michael",
        "alloy":        "am_eric",
        "echo":         "am_liam",
    },
}

EDGE_VOICES = {
    "host1": {
        "default":      "en-US-JennyNeural",
        "professional": "en-US-AriaNeural",
        "energetic":    "en-US-SaraNeural",
        "nova":         "en-US-JennyNeural",
        "indian":       "en-IN-NeerjaExpressiveNeural",
        "british":      "en-GB-SoniaNeural",
        "australian":   "en-AU-NatashaNeural",
    },
    "host2": {
        "default":      "en-US-GuyNeural",
        "professional": "en-US-DavisNeural",
        "energetic":    "en-US-TonyNeural",
        "nova":         "en-US-GuyNeural",
        "indian":       "en-IN-PrabhatNeural",
        "british":      "en-GB-RyanNeural",
        "australian":   "en-AU-WilliamNeural",
    },
}


def _get_voices_for_pair(voice_pair: str) -> Dict[str, Dict[str, str]]:
    pair = VOICE_PAIRS.get(voice_pair, VOICE_PAIRS["american"])
    return {
        "host1": {
            "kokoro":      pair["kokoro_h1"],
            "edge":        pair["edge_h1"],
            "prefer_edge": pair.get("prefer_edge", False),
        },
        "host2": {
            "kokoro":      pair["kokoro_h2"],
            "edge":        pair["edge_h2"],
            "prefer_edge": pair.get("prefer_edge", False),
        },
    }


def _kokoro_voice(speaker: str, voice_pair: str = "american", hint: Optional[str] = None) -> str:
    key = "host1" if speaker in ("host1", "alex", "a") else "host2"
    if hint:
        return KOKORO_VOICES.get(key, KOKORO_VOICES["host2"]).get(hint, KOKORO_VOICES[key]["default"])
    pair = VOICE_PAIRS.get(voice_pair, VOICE_PAIRS["american"])
    return pair["kokoro_h1"] if key == "host1" else pair["kokoro_h2"]


def _edge_voice(speaker: str, voice_pair: str = "american", hint: Optional[str] = None) -> str:
    key = "host1" if speaker in ("host1", "alex", "a") else "host2"
    if hint and "Neural" in hint:
        return hint
    pair = VOICE_PAIRS.get(voice_pair, VOICE_PAIRS["american"])
    return pair["edge_h1"] if key == "host1" else pair["edge_h2"]


def _should_use_edge(voice_pair: str) -> bool:
    return VOICE_PAIRS.get(voice_pair, {}).get("prefer_edge", False)


# TEXT SANITISATION

_PATTERNS = [
    (re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]'),  ''),
    (re.compile(r'[<>]'),                                 ''),
    (re.compile(r'&(?!amp;|lt;|gt;|apos;|quot;)', re.I), ' and '),
    (re.compile(r'\*{1,3}(.*?)\*{1,3}'),                 r'\1'),
    (re.compile(r'_{1,2}(.*?)_{1,2}'),                   r'\1'),
    (re.compile(r'\[.*?\]'),                              ''),
    (re.compile(r'https?://\S+'),                         ''),
    (re.compile(r'#{1,6}\s*'),                            ''),
]


def _clean(text: str) -> str:
    t = text.strip()
    for pat, rep in _PATTERNS:
        t = pat.sub(rep, t)
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'\n+',    ' ', t).strip()
    return t


def _split(text: str, max_chars: int = MAX_CHUNK_CHARS) -> List[str]:
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks, current = [], ""
    for s in sentences:
        if len(current) + len(s) + 1 <= max_chars:
            current = (current + " " + s).strip() if current else s
        else:
            if current:
                chunks.append(current)
            if len(s) > max_chars:
                parts = re.split(r'(?<=[,;])\s+', s)
                sub = ""
                for p in parts:
                    if len(sub) + len(p) + 1 <= max_chars:
                        sub = (sub + " " + p).strip() if sub else p
                    else:
                        if sub: chunks.append(sub)
                        sub = p
                if sub: chunks.append(sub)
                current = ""
            else:
                current = s
    if current:
        chunks.append(current)
    return chunks or [text[:max_chars]]


# SENTENCE-AWARE TRUNCATION  — v3 NEW

def _sentence_aware_truncate(text: str, max_chars: int = 300,
                              seg_idx: int = 0) -> Optional[str]:

    if not text:
        return None
    if len(text) <= max_chars:
        return text

    window = text[:max_chars]
    min_len = max(20, max_chars // 4)  # don't truncate to something trivially short

    # 1. Sentence boundary: . ! ? followed by space or end-of-window
    for boundary in ('. ', '! ', '? '):
        pos = window.rfind(boundary)
        if pos >= min_len:
            result = window[:pos + 1].strip()
            logger.info(
                f"    Seg {seg_idx}: truncated {len(text)} → {len(result)} chars "
                f"at sentence boundary '{boundary.strip()}'"
            )
            return result

    # Also catch terminal punctuation at very end of window (no trailing space)
    for end_char in ('.', '!', '?'):
        if window.rstrip().endswith(end_char):
            result = window.rstrip()
            if len(result) >= min_len:
                logger.info(
                    f"    Seg {seg_idx}: truncated {len(text)} → {len(result)} chars "
                    f"at terminal '{end_char}'"
                )
                return result

    # 2. Clause boundary: , or ; — only if result would be long enough
    for boundary in (', ', '; '):
        pos = window.rfind(boundary)
        if pos >= min_len:
            result = window[:pos].strip()
            logger.info(
                f"    Seg {seg_idx}: truncated {len(text)} → {len(result)} chars "
                f"at clause boundary '{boundary.strip()}'"
            )
            return result

    # 3. Word boundary: find last space in window
    pos = window.rfind(' ')
    if pos >= min_len:
        result = window[:pos].strip()
        logger.warning(
            f"    Seg {seg_idx}: hard word-boundary truncation "
            f"{len(text)} → {len(result)} chars (no punctuation boundary found)"
        )
        return result

    # 4. No safe boundary — skip this segment rather than produce garbled audio
    logger.warning(
        f"    Seg {seg_idx}: no safe truncation point in first {max_chars} chars "
        f"({len(text)} total) — skipping segment to avoid audio gap"
    )
    return None


# KOKORO-ONNX ENGINE

_kokoro_model = None


def _get_kokoro():
    global _kokoro_model
    if _kokoro_model is not None:
        return _kokoro_model
    if not (KOKORO_AVAILABLE and SOUNDFILE_AVAILABLE):
        return None
    try:
        logger.info("Loading Kokoro-ONNX model (first call — ~10-15s on CPU)…")
        _kokoro_model = _KokoroClass(str(_MODEL_PATH), str(_VOICES_PATH))
        logger.info("✓ Kokoro-ONNX model loaded")
        return _kokoro_model
    except Exception as e:
        logger.error(f"Kokoro model load failed: {e}")
        return None


def _kokoro_segment(text: str, voice: str, out_wav: str) -> bool:
    kokoro = _get_kokoro()
    if not kokoro:
        return False
    clean = _clean(text)
    if not clean or len(clean) < 2:
        return False
    chunks   = _split(clean)
    gap      = np.zeros(int(SAMPLE_RATE * 0.07), dtype=np.float32)
    all_pcm: List[np.ndarray] = []
    for i, chunk in enumerate(chunks):
        if not chunk.strip():
            continue
        try:
            samples, _ = kokoro.create(chunk, voice=voice, speed=SPEECH_SPEED, lang="en-us")
            all_pcm.append(samples.astype(np.float32))
            if i < len(chunks) - 1:
                all_pcm.append(gap)
        except Exception as e:
            logger.warning(f"  Kokoro chunk error: {e} — skipping chunk")
    if not all_pcm:
        return False
    try:
        sf.write(out_wav, np.concatenate(all_pcm), SAMPLE_RATE)
        return Path(out_wav).stat().st_size > 200
    except Exception as e:
        logger.error(f"  WAV write error: {e}")
        return False


# EDGE-TTS ENGINE  

async def _edge_tts_call(text: str, voice: str, out_path: str) -> bool:
    try:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(out_path)
        return Path(out_path).exists() and Path(out_path).stat().st_size > 500
    except Exception as e:
        logger.error(f"Edge-TTS async error: {e}")
        return False


async def _edge_segment(text: str, voice: str, out_path: str,
                        seg_idx: int = 0) -> bool:

    clean = _clean(text)
    if not clean or len(clean) < 2:
        return False

    # Pre-flight length check — if extremely long, pre-truncate at sentence boundary
    if len(clean) > 2500:
        truncated = _sentence_aware_truncate(clean, max_chars=2500, seg_idx=seg_idx)
        if truncated:
            clean = truncated
        else:
            clean = clean[:2500]

    # Main retry loop
    for attempt in range(1, TTS_MAX_RETRIES + 1):
        try:
            ok = await asyncio.wait_for(
                _edge_tts_call(clean, voice, out_path),
                timeout=TTS_SEGMENT_TIMEOUT,
            )
            if ok:
                return True
            if attempt < TTS_MAX_RETRIES:
                await asyncio.sleep(TTS_RETRY_DELAY_S)
        except asyncio.TimeoutError:
            logger.warning(
                f"  ⏱️  Seg {seg_idx}: Edge-TTS timeout (attempt {attempt}/{TTS_MAX_RETRIES})"
            )
            if attempt < TTS_MAX_RETRIES:
                await asyncio.sleep(TTS_RETRY_DELAY_S)
        except Exception as e:
            logger.error(f"  TTS attempt {attempt} exception: {e}")
            if attempt < TTS_MAX_RETRIES:
                await asyncio.sleep(TTS_RETRY_DELAY_S)

    # All retries failed — try with sentence-aware truncation at 300 chars
    # v3: This was previously a raw [:300] slice — now sentence-aware
    logger.warning(
        f"   Seg {seg_idx}: all {TTS_MAX_RETRIES} attempts failed "
        f"({len(clean)} chars) — trying sentence-aware 300-char fallback"
    )
    short = _sentence_aware_truncate(clean, max_chars=300, seg_idx=seg_idx)

    if short is None:
        # No safe truncation point — skip segment entirely to avoid audio gap
        logger.warning(
            f"    Seg {seg_idx}: no safe truncation — segment skipped "
            f"(avoids silent gap in final audio)"
        )
        return False

    if len(short) < 10:
        logger.warning(f"    Seg {seg_idx}: truncated to <10 chars — skipping")
        return False

    try:
        ok = await asyncio.wait_for(
            _edge_tts_call(short, voice, out_path),
            timeout=25,
        )
        if ok:
            logger.info(
                f"    Seg {seg_idx}: sentence-aware fallback succeeded "
                f"({len(short)} chars)"
            )
        return ok
    except Exception as e:
        logger.error(f"   Seg {seg_idx}: sentence-aware fallback also failed: {e}")
        return False


# AUDIO CONCATENATION

def _concat_wavs(wav_paths: List[str], out_path: str,
                 pauses: Optional[List[float]] = None) -> bool:
    valid = [p for p in wav_paths if Path(p).exists() and Path(p).stat().st_size > 100]
    if not valid:
        return False
    if len(valid) == 1:
        shutil.copy(valid[0], out_path)
        return True
    try:
        all_pcm: List[np.ndarray] = []
        for i, path in enumerate(valid):
            data, _ = sf.read(path, dtype='float32')
            if data.ndim > 1:
                data = data.mean(axis=1)
            all_pcm.append(data)
            if i < len(valid) - 1:
                pause_s = (pauses[i] if pauses and i < len(pauses) else SILENCE_BETWEEN)
                all_pcm.append(np.zeros(int(SAMPLE_RATE * pause_s), dtype=np.float32))
        sf.write(out_path, np.concatenate(all_pcm), SAMPLE_RATE)
        return Path(out_path).stat().st_size > 200
    except Exception as e:
        logger.error(f"WAV concat failed: {e}")
        return False


def _concat_mp3s(mp3_paths: List[str], out_path: str) -> bool:
    valid = [p for p in mp3_paths if Path(p).exists() and Path(p).stat().st_size > 100]
    if not valid:
        return False
    if len(valid) == 1:
        shutil.copy(valid[0], out_path)
        return True

    if MOVIEPY_AVAILABLE:
        try:
            clips = [AudioFileClip(p) for p in valid]
            final = concatenate_audioclips(clips)
            final.write_audiofile(out_path, fps=44100, nbytes=2,
                                  codec='libmp3lame', verbose=False, logger=None)
            for c in clips:
                try: c.close()
                except: pass
            try: final.close()
            except: pass
            if Path(out_path).exists() and Path(out_path).stat().st_size > 500:
                return True
        except Exception as e:
            logger.warning(f"MoviePy concat failed: {e}")

    if PYDUB_AVAILABLE:
        try:
            from pydub import AudioSegment
            combined = AudioSegment.empty()
            for p in valid:
                combined += AudioSegment.from_mp3(p)
            combined.export(out_path, format="mp3")
            if Path(out_path).exists() and Path(out_path).stat().st_size > 500:
                return True
        except Exception as e:
            logger.warning(f"pydub concat failed: {e}")

    try:
        with open(out_path, 'wb') as fout:
            for p in valid:
                with open(p, 'rb') as fin:
                    fout.write(fin.read())
        logger.warning("Used binary MP3 concat (may have minor audio glitches)")
        return True
    except Exception as e:
        logger.error(f"Binary concat failed: {e}")
        return False


# MAIN SERVICE CLASS

class TTSService:

    def __init__(self):
        if KOKORO_AVAILABLE and SOUNDFILE_AVAILABLE:
            engine = "Kokoro-ONNX (100% local, Python 3.13 ✓)"
        elif EDGE_TTS_AVAILABLE:
            engine = "Edge-TTS fallback (online — install kokoro-onnx for local)"
        else:
            engine = "⚠ NO TTS ENGINE AVAILABLE"
        logger.info(f"✓ TTS Service ready ({engine})")

    def generate_podcast_audio(self, script: Dict, voice_pair: str = "american") -> Dict:
        """
        Main entry point — called via asyncio.to_thread().
        voice_pair: "american" | "british" | "indian" | "australian"
        """
        segments = script.get("segments", [])
        if not segments:
            return {"success": False, "audio_url": None, "error": "No segments"}

        pair_label = VOICE_PAIRS.get(voice_pair, VOICE_PAIRS["american"]).get("label", voice_pair)
        logger.info(f"🎙️ Starting podcast generation: {len(segments)} segments  [{pair_label}]")

        use_edge_forced = _should_use_edge(voice_pair)

        if use_edge_forced:
            if EDGE_TTS_AVAILABLE:
                logger.info(f"  Using Edge-TTS for {pair_label} accent")
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    result = loop.run_until_complete(
                        self._run_edge_tts(segments, voice_pair=voice_pair)
                    )
                    loop.close()
                    return result
                except Exception as e:
                    logger.warning(f"Edge-TTS failed: {e} — falling back to Kokoro")
            else:
                logger.warning(
                    f"edge-tts not installed — pip install edge-tts for {pair_label} voices"
                )
                logger.warning("Falling back to Kokoro with American voices")

        if KOKORO_AVAILABLE and SOUNDFILE_AVAILABLE:
            return self._run_kokoro(segments, voice_pair=voice_pair)

        if EDGE_TTS_AVAILABLE:
            logger.warning("Kokoro not ready → using Edge-TTS")
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self._run_edge_tts(segments, voice_pair=voice_pair)
                )
                loop.close()
                return result
            except Exception as e:
                return {"success": False, "audio_url": None, "error": str(e)}

        return {
            "success": False, "audio_url": None,
            "error": (
                "No TTS engine available.\n"
                "Local: pip install kokoro-onnx soundfile + download model files\n"
                "Online fallback: pip install edge-tts"
            ),
        }

    # Kokoro pipeline

    def _run_kokoro(self, segments: List[Dict], voice_pair: str = "american") -> Dict:
        wav_files: List[Optional[str]] = []
        pauses:    List[float]         = []
        prev_speaker:  Optional[str]   = None
        succeeded = 0

        for i, seg in enumerate(segments):
            speaker    = seg.get("speaker", "host2")
            text       = seg.get("text", "").strip()
            voice_hint = seg.get("voice")

            if not text:
                wav_files.append(None)
                continue

            voice    = _kokoro_voice(speaker, voice_pair, voice_hint)
            wav_path = str(AUDIO_DIR / f"{uuid.uuid4()}.wav")
            logger.info(f"   Segment {i+1}/{len(segments)} ({speaker} / {voice})…")

            ok = _kokoro_segment(text, voice, wav_path)
            if ok:
                wav_files.append(wav_path)
                pause = SILENCE_SAME if speaker == prev_speaker else SILENCE_BETWEEN
                pauses.append(pause)
                succeeded += 1
            else:
                logger.warning(f"   Segment {i+1} failed — skipping")
                wav_files.append(None)

            prev_speaker = speaker

        valid = [f for f in wav_files if f is not None]
        logger.info(f"   {succeeded}/{len(segments)} segments synthesized")

        if not valid:
            return {"success": False, "audio_url": None,
                    "error": "All Kokoro segments failed. Check model files."}

        logger.info("   Concatenating audio…")
        name     = f"podcast_{uuid.uuid4().hex[:8]}.wav"
        out_path = str(AUDIO_DIR / name)
        ok       = _concat_wavs(valid, out_path, pauses)

        for f in valid:
            try: Path(f).unlink(missing_ok=True)
            except: pass

        if not ok:
            return {"success": False, "audio_url": None, "error": "Audio concat failed"}

        size_kb   = Path(out_path).stat().st_size // 1024
        audio_url = f"/static/audio/{name}"
        logger.info(f" Podcast ready: {audio_url}  ({size_kb} KB)")

        return {
            "success":              True,
            "audio_url":            audio_url,
            "error":                None,
            "engine":               "kokoro-onnx",
            "voice_pair":           voice_pair,
            "segments_synthesized": succeeded,
            "segments_total":       len(segments),
        }

    #  Edge-TTS pipeline  

    async def _run_edge_tts(self, segments: List[Dict], voice_pair: str = "american") -> Dict:
        mp3_files: List[Optional[str]] = []
        succeeded = 0

        for i, seg in enumerate(segments):
            speaker    = seg.get("speaker", "host2")
            text       = seg.get("text", "").strip()
            voice_hint = seg.get("voice")

            if not text:
                mp3_files.append(None)
                continue

            voice    = _edge_voice(speaker, voice_pair, voice_hint)
            mp3_path = str(AUDIO_DIR / f"{uuid.uuid4()}.mp3")
            logger.info(f"   Segment {i+1}/{len(segments)} ({speaker} / {voice})…")

            #  pass seg_idx so truncation logs show which segment was affected
            ok = await _edge_segment(text, voice, mp3_path, seg_idx=i + 1)
            if ok:
                mp3_files.append(mp3_path)
                succeeded += 1
            else:
                logger.warning(f"   Segment {i+1} failed — skipping")
                mp3_files.append(None)

        valid = [f for f in mp3_files if f is not None]
        logger.info(f"   {succeeded}/{len(segments)} segments synthesized")

        if not valid:
            return {"success": False, "audio_url": None,
                    "error": "All Edge-TTS segments failed. Check internet connection."}

        logger.info("   Mixing audio clips…")
        name     = f"podcast_{uuid.uuid4().hex[:8]}.mp3"
        out_path = str(AUDIO_DIR / name)
        ok       = _concat_mp3s(valid, out_path)

        for f in valid:
            try: Path(f).unlink(missing_ok=True)
            except: pass

        if not ok:
            return {"success": False, "audio_url": None, "error": "Audio mixing failed"}

        size_kb   = Path(out_path).stat().st_size // 1024
        audio_url = f"/static/audio/{name}"
        logger.info(f" Podcast ready: {audio_url}  ({size_kb} KB)")

        return {
            "success":              True,
            "audio_url":            audio_url,
            "error":                None,
            "engine":               "edge-tts",
            "voice_pair":           voice_pair,
            "segments_synthesized": succeeded,
            "segments_total":       len(segments),
        }

    def synthesize_text(self, text: str, speaker: str = "host2",
                        voice_pair: str = "american",
                        voice_hint: Optional[str] = None) -> Optional[str]:
        if KOKORO_AVAILABLE and SOUNDFILE_AVAILABLE and not _should_use_edge(voice_pair):
            voice    = _kokoro_voice(speaker, voice_pair, voice_hint)
            out_path = str(AUDIO_DIR / f"{uuid.uuid4()}.wav")
            return out_path if _kokoro_segment(text, voice, out_path) else None
        if EDGE_TTS_AVAILABLE:
            voice    = _edge_voice(speaker, voice_pair, voice_hint)
            out_path = str(AUDIO_DIR / f"{uuid.uuid4()}.mp3")
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                ok   = loop.run_until_complete(
                    _edge_segment(text, voice, out_path, seg_idx=0)
                )
                loop.close()
                return out_path if ok else None
            except Exception as e:
                logger.error(f"synthesize_text failed: {e}")
        return None
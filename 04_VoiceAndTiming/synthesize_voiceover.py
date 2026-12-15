import argparse
import asyncio
import copy
import gc
import json
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

STEP_DIR = Path(__file__).resolve().parent

DEFAULT_TTS_ENGINE = "auto"  # auto -> qwen3-mlx (Apple Silicon) -> qwen3-torch (Linux/Windows CUDA/CPU) -> edge-tts
DEFAULT_TTS_MODEL_MLX = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit"
DEFAULT_TTS_MODEL_TORCH = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
DEFAULT_TTS_VOICE = "ryan"
DEFAULT_EDGE_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_EDGE_RATE = "-3%"
DEFAULT_TTS_INSTRUCT = (
    "Fast-paced, energetic young male YouTube Shorts narrator, "
    "crisp conversational tone, slightly amused and upbeat."
)
EMOTIONAL_TTS_INSTRUCT_MAP = {
    "curiosity": (
        "Fast-paced, energetic young male YouTube Shorts narrator, "
        "intrigued and inquisitive conversational tone, leaning in on mysteries and reveals."
    ),
    "awe": (
        "Fast-paced, energetic young male YouTube Shorts narrator, "
        "genuinely amazed and wonder-struck conversational tone, building punchy scale and awe."
    ),
    "surprise": (
        "Fast-paced, energetic young male YouTube Shorts narrator, "
        "sharp incredulous tone with crisp comedic disbelief on counter-intuitive twists."
    ),
    "humor": (
        "Fast-paced, energetic young male YouTube Shorts narrator, "
        "playful, amused, deadpan-witty conversational tone with lively comedic timing."
    ),
    "mild_outrage": (
        "Fast-paced, energetic young male YouTube Shorts narrator, "
        "fired-up, mildly indignant and incredulous conversational tone exposing an unfair trick."
    ),
}
DEFAULT_TTS_LANG = "English"
DEFAULT_TTS_SEED = 42
DEFAULT_SAMPLE_RATE = 24000
DEFAULT_STT_MODEL = "mlx-community/whisper-base-mlx"
DEFAULT_FASTER_WHISPER_MODEL = "base.en"


def is_apple_silicon_mlx_available() -> bool:
    if sys.platform != "darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
        return False
    try:
        import mlx.core  # noqa: F401
        import mlx_audio.tts.utils  # noqa: F401
        return True
    except Exception:
        return False


def is_qwen_tts_torch_available() -> bool:
    try:
        import qwen_tts  # noqa: F401
        import torch  # noqa: F401
        return True
    except Exception:
        return False


def sanitize_tts_text(text: str) -> str:
    """Strip raw markdown symbols while preserving intentional prosody punctuation (—, ..., commas, periods)."""
    cleaned = re.sub(r"[*_#`~<>]+", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _trim_silence(audio_np: np.ndarray, sr: int, threshold: float = 0.010, pad_sec: float = 0.035) -> np.ndarray:
    abs_env = np.abs(audio_np)
    non_silent = np.where(abs_env > threshold)[0]
    if len(non_silent) > 0:
        pad = int(pad_sec * sr)
        s_idx = max(0, int(non_silent[0]) - pad)
        e_idx = min(len(audio_np), int(non_silent[-1]) + pad)
        return audio_np[s_idx:e_idx]
    return audio_np


def _resample_audio(audio_np: np.ndarray, src_sr: int, dst_sr: int, tmp_stem: Path) -> np.ndarray:
    if src_sr == dst_sr:
        return audio_np
    tmp_in = tmp_stem.with_suffix(".tmp_src.wav")
    tmp_out = tmp_stem.with_suffix(".tmp_dst.wav")
    try:
        sf.write(str(tmp_in), audio_np, src_sr)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(tmp_in), "-ar", str(dst_sr), "-ac", "1", str(tmp_out)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        resampled, _ = sf.read(str(tmp_out), dtype="float32")
        return np.asarray(resampled, dtype=np.float32).flatten()
    finally:
        tmp_in.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)


def synthesize_beats_qwen3(tasks_spec: list[dict], model_id: str, sr: int) -> None:
    """Synthesize beat WAVs locally on Apple Silicon via MLX Qwen3-TTS CustomVoice with locked voice consistency."""
    if not tasks_spec:
        return

    import mlx.core as mx
    from mlx_audio.tts.utils import load_model as load_tts

    print(f"Loading local Qwen3-TTS model: {model_id} ...")
    tts_model = load_tts(model_id)
    try:
        for spec in tasks_spec:
            clean_text = sanitize_tts_text(spec["text"])
            out_wav: Path = spec["out_wav"]
            voice: str = spec["voice"]
            instruct: str = spec["instruct"]
            beat_index: int = int(spec["beat_index"])
            seed_offset: int = int(spec.get("seed_offset", 0))
            word_count = max(1, len(clean_text.split()))
            max_tokens = max(240, min(1400, word_count * 26))

            last_err: Exception | None = None
            audio_final: np.ndarray | None = None

            for attempt in range(3):
                try:
                    seed = DEFAULT_TTS_SEED + beat_index * 1009 + seed_offset * 37 + attempt * 13
                    mx.random.seed(seed)
                    chunks: list[np.ndarray] = []
                    gen_sr = sr
                    for result in tts_model.generate(
                        text=clean_text,
                        voice=voice,
                        instruct=instruct,
                        lang_code=DEFAULT_TTS_LANG,
                        max_tokens=max_tokens,
                    ):
                        chunk = np.asarray(result.audio, dtype=np.float32).flatten()
                        if chunk.size > 0:
                            chunks.append(chunk)
                        if getattr(result, "sample_rate", None):
                            gen_sr = int(result.sample_rate)

                    if not chunks:
                        raise RuntimeError("Qwen3-TTS returned empty audio")

                    audio_np = np.concatenate(chunks)
                    audio_np = _resample_audio(audio_np, gen_sr, sr, out_wav)
                    audio_np = _trim_silence(audio_np, sr)
                    dur_sec = len(audio_np) / sr
                    if dur_sec < 0.35:
                        raise RuntimeError(f"Qwen3-TTS audio abnormally short ({dur_sec:.2f}s)")
                    audio_final = audio_np
                    break
                except Exception as exc:
                    last_err = exc

            if audio_final is None:
                raise RuntimeError(
                    f"Qwen3-TTS synthesis failed for {out_wav.name} after 3 attempts: {last_err}"
                ) from last_err

            sf.write(str(out_wav), audio_final, sr)
    finally:
        del tts_model
        gc.collect()
        mx.clear_cache()


def synthesize_beats_qwen3_torch(tasks_spec: list[dict], model_id: str, sr: int) -> None:
    """Synthesize beat WAVs on Linux/Windows (CUDA GPU or CPU) using official PyPI `qwen-tts` with the exact same Qwen3-TTS 1.7B CustomVoice speaker."""
    if not tasks_spec:
        return

    import torch
    from qwen_tts import Qwen3TTSModel

    use_cuda = torch.cuda.is_available()
    device_map = "cuda:0" if use_cuda else "cpu"
    dtype = torch.bfloat16 if use_cuda else torch.float32
    print(f"Loading local Qwen3-TTS (PyTorch {device_map}): {model_id} ...")

    load_kwargs: dict = {"device_map": device_map, "dtype": dtype}
    if use_cuda:
        try:
            import flash_attn  # noqa: F401

            load_kwargs["attn_implementation"] = "flash_attention_2"
        except Exception:
            pass

    tts_model = Qwen3TTSModel.from_pretrained(model_id, **load_kwargs)
    try:
        for spec in tasks_spec:
            clean_text = sanitize_tts_text(spec["text"])
            out_wav: Path = spec["out_wav"]
            voice: str = spec["voice"]
            instruct: str = spec["instruct"]
            beat_index: int = int(spec["beat_index"])
            seed_offset: int = int(spec.get("seed_offset", 0))
            word_count = max(1, len(clean_text.split()))
            max_new_tokens = max(240, min(1400, word_count * 26))

            last_err: Exception | None = None
            audio_final: np.ndarray | None = None

            for attempt in range(3):
                try:
                    seed = DEFAULT_TTS_SEED + beat_index * 1009 + seed_offset * 37 + attempt * 13
                    torch.manual_seed(seed)
                    if use_cuda:
                        torch.cuda.manual_seed_all(seed)

                    wavs, gen_sr = tts_model.generate_custom_voice(
                        text=clean_text,
                        language=DEFAULT_TTS_LANG,
                        speaker=voice,
                        instruct=instruct,
                        max_new_tokens=max_new_tokens,
                    )
                    if not wavs or len(wavs[0]) == 0:
                        raise RuntimeError("qwen-tts returned empty audio")

                    audio_np = np.asarray(wavs[0], dtype=np.float32).flatten()
                    audio_np = _resample_audio(audio_np, int(gen_sr), sr, out_wav)
                    audio_np = _trim_silence(audio_np, sr)
                    dur_sec = len(audio_np) / sr
                    if dur_sec < 0.35:
                        raise RuntimeError(f"qwen-tts audio abnormally short ({dur_sec:.2f}s)")
                    audio_final = audio_np
                    break
                except Exception as exc:
                    last_err = exc

            if audio_final is None:
                raise RuntimeError(
                    f"Qwen3-TTS (PyTorch) synthesis failed for {out_wav.name} after 3 attempts: {last_err}"
                ) from last_err

            sf.write(str(out_wav), audio_final, sr)
    finally:
        del tts_model
        gc.collect()
        if use_cuda:
            torch.cuda.empty_cache()


async def _synthesize_edge_segment_async(
    segment_text: str,
    voice: str,
    rate: str,
    sr: int,
    tmp_stem: Path,
    max_attempts: int = 4,
) -> np.ndarray:
    import edge_tts

    tmp_mp3 = tmp_stem.with_suffix(".tmp_edge.mp3")
    tmp_wav = tmp_stem.with_suffix(".tmp_24k.wav")
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        try:
            communicate = edge_tts.Communicate(segment_text, voice, rate=rate)
            await asyncio.wait_for(communicate.save(str(tmp_mp3)), timeout=18.0)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(tmp_mp3), "-ar", str(sr), "-ac", "1", str(tmp_wav)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            audio_np, _ = sf.read(str(tmp_wav), dtype="float32")
            audio_np = np.asarray(audio_np, dtype=np.float32).flatten()
            return _trim_silence(audio_np, sr)
        except Exception as exc:
            last_err = exc
            if exc.__class__.__name__ == "NoAudioReceived" and attempt >= 3:
                break
            await asyncio.sleep(0.9 * (attempt + 1))
        finally:
            tmp_mp3.unlink(missing_ok=True)
            tmp_wav.unlink(missing_ok=True)
    raise RuntimeError(f"Edge TTS failed on {segment_text!r}: {repr(last_err)}")


def synthesize_beats_edge(tasks_spec: list[dict], edge_voice: str, edge_rate: str, sr: int) -> None:
    """Cross-platform fallback TTS via Microsoft edge-tts for Linux/Windows/non-MLX hosts."""
    if not tasks_spec:
        return

    async def _run() -> None:
        for spec in tasks_spec:
            clean_text = sanitize_tts_text(spec["text"])
            out_wav: Path = spec["out_wav"]
            voice = spec.get("edge_voice", edge_voice)
            rate = spec.get("rate") or edge_rate
            audio_np = await _synthesize_edge_segment_async(clean_text, voice, rate, sr, out_wav)
            sf.write(str(out_wav), audio_np, sr)
            await asyncio.sleep(0.25)

    print(f"Synthesizing {len(tasks_spec)} beat(s) via cross-platform edge-tts ({edge_voice}) ...")
    asyncio.run(_run())


def load_whisper_backend():
    """Load mlx-whisper on Apple Silicon, or faster-whisper on Linux/Windows/x86."""
    if is_apple_silicon_mlx_available():
        from mlx_audio.stt.utils import load_model as load_stt

        stt_model = load_stt(DEFAULT_STT_MODEL)
        if getattr(stt_model, "_processor", None) is None:
            from transformers import WhisperProcessor

            try:
                stt_model._processor = WhisperProcessor.from_pretrained("openai/whisper-base", local_files_only=True)
            except Exception:
                stt_model._processor = WhisperProcessor.from_pretrained("openai/whisper-base")
        return ("mlx", stt_model)

    from faster_whisper import WhisperModel

    print(f"Loading cross-platform faster-whisper ({DEFAULT_FASTER_WHISPER_MODEL}, CPU int8) ...")
    return ("faster_whisper", WhisperModel(DEFAULT_FASTER_WHISPER_MODEL, device="cpu", compute_type="int8"))


def transcribe_word_timestamps(stt_backend: tuple[str, object], wav_path: str, dur_sec: float) -> list[tuple[float, float, str]]:
    kind, model = stt_backend
    whisper_words: list[tuple[float, float, str]] = []
    if kind == "mlx":
        res = model.generate(wav_path, language="en", word_timestamps=True)
        for seg in getattr(res, "segments", []):
            for w in seg.get("words", []):
                w_start = float(w.get("start", 0.0))
                w_end = float(w.get("end", w_start + 0.15))
                if w_end > w_start:
                    whisper_words.append((w_start, min(dur_sec, w_end), w.get("word", "").strip()))
    else:
        segments, _ = model.transcribe(wav_path, language="en", word_timestamps=True)
        for seg in segments:
            for w in getattr(seg, "words", None) or []:
                w_start = float(getattr(w, "start", 0.0))
                w_end = float(getattr(w, "end", w_start + 0.15))
                if w_end > w_start:
                    whisper_words.append((w_start, min(dur_sec, w_end), str(getattr(w, "word", "")).strip()))
    return whisper_words


NUMBER_WORD_MAP = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100", "thousand": "1000",
    "million": "1000000", "billion": "1000000000", "percent": "pct",
    "cents": "c", "cent": "c", "dollars": "usd", "dollar": "usd", "bucks": "usd",
}


def normalize_token(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "", text.lower())
    return NUMBER_WORD_MAP.get(cleaned, cleaned)


def canonicalize_numeric_stream(words: list[str]) -> list[str]:
    """Merge split numeric tokens like ['$1', '.50'] -> ['150'] and normalize number words."""
    merged: list[str] = []
    for raw in words:
        s = raw.strip()
        if not s:
            continue
        if merged and re.match(r"^\.\d+$", s) and re.search(r"\d$", merged[-1]):
            merged[-1] = merged[-1] + s
        else:
            merged.append(s)
    out: list[str] = []
    for tok in merged:
        norm = normalize_token(tok)
        if norm:
            out.append(norm)
    return out


def compute_alignment_score(display_words: list[str], whisper_words: list[str]) -> float:
    norm_disp = canonicalize_numeric_stream(display_words)
    norm_whisp = canonicalize_numeric_stream(whisper_words)
    if not norm_disp:
        return 1.0
    if not norm_whisp:
        return 0.0
    whisp_counts: dict[str, int] = {}
    for w in norm_whisp:
        whisp_counts[w] = whisp_counts.get(w, 0) + 1
    matched = 0
    for w in norm_disp:
        if whisp_counts.get(w, 0) > 0:
            matched += 1
            whisp_counts[w] -= 1
        else:
            # Partial / digit-fragment match for compound numbers (e.g. "$1.50" vs ["1", "50"])
            for k, count in list(whisp_counts.items()):
                if count > 0 and (w in k or k in w) and (len(k) >= 2 or (w.isdigit() and k.isdigit())):
                    matched += 1
                    whisp_counts[k] -= 1
                    break
    return round(matched / len(norm_disp), 3)


def synth_sfx(sr: int, total_samples: int, beat_starts_sec: list[float]) -> np.ndarray:
    sfx = np.zeros(total_samples, dtype=np.float32)
    for idx, t0 in enumerate(beat_starts_sec):
        s0 = int(t0 * sr)
        dur = int(0.14 * sr)
        if s0 + dur < total_samples:
            t = np.linspace(0, 0.14, dur, endpoint=False)
            freq = 440.0 if idx % 2 == 0 else 528.0
            env = np.exp(-t * 38.0) * np.sin(np.pi * np.minimum(1.0, t / 0.008))
            tick = np.sin(2 * np.pi * freq * t) * env
            sfx[s0 : s0 + dur] += 0.022 * tick.astype(np.float32)
    return sfx


def align_phrases_with_whisper(
    stt_backend,
    wav_path: str,
    phrases: list[list[str]],
    beat_start_sec: float,
    dur_sec: float,
    fps: int,
):
    whisper_words = transcribe_word_timestamps(stt_backend, wav_path, dur_sec)

    flat_display = []
    for p_idx, phrase in enumerate(phrases):
        for w_idx, tok in enumerate(phrase):
            flat_display.append((p_idx, w_idx, tok))

    n_disp = len(flat_display)
    n_whisp = len(whisper_words)
    beat_start_frame = int(round(beat_start_sec * fps))
    beat_end_frame = int(round((beat_start_sec + dur_sec) * fps))
    beat_duration_frames = max(1, beat_end_frame - beat_start_frame)

    words_meta = []
    phrases_meta = []

    if n_whisp >= 2 and n_disp > 0:
        for i, (p_idx, w_idx, tok) in enumerate(flat_display):
            w_pos = i * (n_whisp / n_disp)
            idx_lo = min(n_whisp - 1, int(np.floor(w_pos)))
            idx_hi = min(
                n_whisp - 1,
                max(idx_lo, int(np.ceil((i + 1) * (n_whisp / n_disp) - 1))),
            )
            t0 = whisper_words[idx_lo][0]
            t1 = max(t0 + 0.08, whisper_words[idx_hi][1])
            words_meta.append(
                {
                    "word": tok,
                    "phraseIndex": p_idx,
                    "wordIndexInPhrase": w_idx,
                    "startSec": round(beat_start_sec + t0, 3),
                    "endSec": round(beat_start_sec + t1, 3),
                    "startFrame": int(round((beat_start_sec + t0) * fps)),
                    "endFrame": int(round((beat_start_sec + t1) * fps)),
                }
            )
    else:
        w_cursor = beat_start_sec
        step = dur_sec / max(1, n_disp)
        for p_idx, w_idx, tok in flat_display:
            words_meta.append(
                {
                    "word": tok,
                    "phraseIndex": p_idx,
                    "wordIndexInPhrase": w_idx,
                    "startSec": round(w_cursor, 3),
                    "endSec": round(w_cursor + step, 3),
                    "startFrame": int(round(w_cursor * fps)),
                    "endFrame": int(round((w_cursor + step) * fps)),
                }
            )
            w_cursor += step

    # Enforce monotonic contiguous word windows with >= 0.06s (4 frames) hold
    for i in range(len(words_meta)):
        if i == 0:
            words_meta[i]["startSec"] = round(beat_start_sec, 3)
            words_meta[i]["startFrame"] = beat_start_frame
        if i < len(words_meta) - 1:
            mid = max(words_meta[i]["startSec"] + 0.06, words_meta[i + 1]["startSec"])
            max_mid = (beat_start_sec + dur_sec) - (len(words_meta) - 1 - i) * 0.06
            mid = min(mid, max_mid)
            words_meta[i]["endSec"] = round(mid, 3)
            words_meta[i]["endFrame"] = int(round(mid * fps))
            words_meta[i + 1]["startSec"] = round(mid, 3)
            words_meta[i + 1]["startFrame"] = int(round(mid * fps))
        else:
            words_meta[i]["endSec"] = round(beat_start_sec + dur_sec, 3)
            words_meta[i]["endFrame"] = beat_end_frame

        words_meta[i]["localStartFrame"] = max(0, words_meta[i]["startFrame"] - beat_start_frame)
        words_meta[i]["localEndFrame"] = min(
            beat_duration_frames, max(words_meta[i]["localStartFrame"] + 1, words_meta[i]["endFrame"] - beat_start_frame)
        )

    for p_idx, phrase in enumerate(phrases):
        p_words = [w for w in words_meta if w["phraseIndex"] == p_idx]
        if p_words:
            p_start_frame = p_words[0]["startFrame"]
            p_end_frame = p_words[-1]["endFrame"]
        else:
            p_start_frame = beat_start_frame
            p_end_frame = beat_end_frame
        phrases_meta.append(
            {
                "phraseIndex": p_idx,
                "text": " ".join(phrase),
                "words": p_words,
                "startFrame": p_start_frame,
                "endFrame": p_end_frame,
                "localStartFrame": max(0, p_start_frame - beat_start_frame),
                "localEndFrame": min(beat_duration_frames, p_end_frame - beat_start_frame),
            }
        )

    whisper_transcript = " ".join(w[2] for w in whisper_words).strip()
    alignment_score = compute_alignment_score(
        [tok for _, _, tok in flat_display],
        [w[2] for w in whisper_words],
    )

    return words_meta, phrases_meta, whisper_transcript, alignment_score


def resolve_stage_timeline(
    raw_timeline: list[dict],
    phrases_meta: list[dict],
    beat_start_frame: int,
    beat_end_frame: int,
) -> list[dict]:
    beat_duration_frames = max(1, beat_end_frame - beat_start_frame)
    if not raw_timeline:
        return []

    n_phrases = len(phrases_meta)
    resolved = copy.deepcopy(raw_timeline)
    n_cues = len(resolved)
    min_cue_frames = min(6, max(1, beat_duration_frames // max(1, n_cues)))

    raw_bounds: list[tuple[int, int]] = []
    for idx, cue in enumerate(resolved):
        if n_phrases > 0:
            s_idx = min(max(0, int(cue.get("startPhraseIndex", 0))), n_phrases - 1)
            e_idx = min(max(s_idx, int(cue.get("endPhraseIndex", s_idx))), n_phrases - 1)
            s_off = min(1.0, max(0.0, float(cue.get("startOffset", 0.0))))
            e_off = min(1.0, max(0.0, float(cue.get("endOffset", 1.0))))

            p_start = phrases_meta[s_idx]
            p_end = phrases_meta[e_idx]
            p_start_dur = max(1, p_start["endFrame"] - p_start["startFrame"])
            p_end_dur = max(1, p_end["endFrame"] - p_end["startFrame"])

            g_start = int(round(p_start["startFrame"] + s_off * p_start_dur))
            g_end = int(round(p_end["startFrame"] + e_off * p_end_dur))
        else:
            step = beat_duration_frames / max(1, n_cues)
            g_start = int(round(beat_start_frame + idx * step))
            g_end = int(round(beat_start_frame + (idx + 1) * step))
        raw_bounds.append((g_start, g_end))

    cursor_global = beat_start_frame
    for idx, cue in enumerate(resolved):
        cue["cueIndex"] = idx
        _, raw_end = raw_bounds[idx]
        if idx == 0:
            g_start = beat_start_frame
        else:
            g_start = cursor_global

        if idx == n_cues - 1:
            g_end = beat_end_frame
        else:
            remaining_cues = n_cues - 1 - idx
            max_allowed_end = beat_end_frame - remaining_cues * min_cue_frames
            g_end = max(g_start + min_cue_frames, min(max_allowed_end, raw_end))

        cursor_global = g_end
        local_start = max(0, g_start - beat_start_frame)
        local_end = min(beat_duration_frames, g_end - beat_start_frame)

        cue["startFrame"] = g_start
        cue["endFrame"] = g_end
        cue["localStartFrame"] = local_start
        cue["localEndFrame"] = local_end
        cue["durationInFrames"] = max(1, local_end - local_start)

        active_speakers: list[str] = []
        for actor in cue.get("actors", []):
            if not isinstance(actor, dict):
                continue
            aid = str(actor["actorId"]).strip().lower()
            actor["actorId"] = aid
            if actor.get("speaking"):
                active_speakers.append(aid)

        cue["activeSpeakerIds"] = active_speakers

    return resolved


def compute_pop_open(envelope: list[float], threshold: float = 0.14) -> list[int]:
    return [1 if val >= threshold else 0 for val in envelope]


def compute_actor_pop_open(
    pop_open: list[int],
    resolved_timeline: list[dict],
) -> dict[str, list[int]]:
    total_frames = len(pop_open)
    actor_ids: set[str] = set()
    for cue in resolved_timeline:
        for actor in cue.get("actors", []):
            if isinstance(actor, dict) and actor.get("actorId"):
                actor_ids.add(str(actor["actorId"]).strip().lower())

    actor_map: dict[str, list[int]] = {aid: [0] * total_frames for aid in sorted(actor_ids)}
    for cue in resolved_timeline:
        l_start = int(cue.get("localStartFrame", 0))
        l_end = int(cue.get("localEndFrame", total_frames))
        speaking_ids = {str(s).strip().lower() for s in cue.get("activeSpeakerIds", [])}
        for f_idx in range(max(0, l_start), min(total_frames, l_end)):
            for aid in speaking_ids:
                if aid in actor_map:
                    actor_map[aid][f_idx] = pop_open[f_idx]

    return actor_map


def parse_only_beats(raw_spec: str | None) -> set[str]:
    if not raw_spec:
        return set()
    return {item.strip() for item in raw_spec.split(",") if item.strip()}


def main():
    parser = argparse.ArgumentParser(
        description="Step 04: Synthesize voiceover, align words/phrases with Whisper, and compile stageTimeline into exact 60fps frames."
    )
    parser.add_argument(
        "--storyboard",
        "--script",
        dest="storyboard",
        required=True,
        help="Path to 03_storyboard.json containing 'beats' and 'stageTimeline'.",
    )
    parser.add_argument(
        "--out-dir",
        required=True,
        help="Output directory (e.g. Results/<video_id>) where voiceover.wav and 04_timing.json will be written.",
    )
    parser.add_argument(
        "--engine",
        choices=["auto", "qwen3-mlx", "qwen3-torch", "edge-tts"],
        default=DEFAULT_TTS_ENGINE,
        help="TTS backend: 'auto' uses Qwen3-TTS MLX on Apple Silicon, Qwen3-TTS PyTorch (`qwen-tts`) on Linux/Windows CUDA/CPU, and edge-tts only if neither is installed.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=f"Override Qwen3-TTS model ID (defaults to {DEFAULT_TTS_MODEL_MLX} on MLX or {DEFAULT_TTS_MODEL_TORCH} on PyTorch).",
    )
    parser.add_argument(
        "--voice",
        default=DEFAULT_TTS_VOICE,
        help=f"Qwen3-TTS CustomVoice speaker ID (default: {DEFAULT_TTS_VOICE}) or Edge TTS voice when --engine edge-tts.",
    )
    parser.add_argument(
        "--instruct",
        default=None,
        help="Optional Qwen3-TTS narrator style override (defaults to the storyboard's emotionalTrigger preset or DEFAULT_TTS_INSTRUCT).",
    )
    parser.add_argument(
        "--rate",
        default=DEFAULT_EDGE_RATE,
        help="Speaking rate adjustment when using edge-tts fallback (default: -3%%).",
    )
    parser.add_argument(
        "--only-beats",
        default=None,
        help="Optional comma-separated beat indices or beat IDs to force re-synthesizing (e.g. '0,4' or 'beat_01_hook').",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-synthesizing all beats even if cached WAV files exist.",
    )
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument(
        "--seamless-loop",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Trim lead-in/tail-out silence (~0.10s total wrap seam) and suppress the Beat-0 click for seamless end-to-start Shorts looping (auto-enabled when 03_storyboard.json includes seamlessLoop=true or loopBridge).",
    )
    args = parser.parse_args()

    storyboard_path = Path(args.storyboard).resolve()
    out_dir = Path(args.out_dir).resolve()
    beats_cache_dir = out_dir / "beats_audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    beats_cache_dir.mkdir(parents=True, exist_ok=True)

    # Enforce strict Step 03 canonical schema before running TTS / Whisper
    validator_dir = str(Path(__file__).resolve().parent.parent)
    if validator_dir not in sys.path:
        sys.path.insert(0, validator_dir)
    from validate_step_output import validate_step_03

    schema_errors = validate_step_03(storyboard_path.parent)
    if schema_errors:
        print("ERROR: 03_storyboard.json failed canonical Step 03 schema validation:", file=sys.stderr)
        for err in schema_errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    script_data = json.loads(storyboard_path.read_text(encoding="utf-8"))
    beats = script_data["beats"]
    force_beats = parse_only_beats(args.only_beats)
    emotional_trigger = str(script_data.get("emotionalTrigger", "")).strip() or None
    base_instruct = (
        args.instruct
        if args.instruct is not None
        else EMOTIONAL_TTS_INSTRUCT_MAP.get(emotional_trigger or "", DEFAULT_TTS_INSTRUCT)
    )

    if args.seamless_loop is not None:
        seamless_loop = bool(args.seamless_loop)
    elif "seamlessLoop" in script_data:
        seamless_loop = bool(script_data["seamlessLoop"])
    else:
        seamless_loop = bool(script_data.get("loopBridge"))

    sr = DEFAULT_SAMPLE_RATE
    fps = args.fps
    lead_in_sec = 0.04 if seamless_loop else 0.15
    breath_gap_sec = 0.12
    loop_tail_sec = 0.06
    tail_out_sec = 0.0 if seamless_loop else 0.35

    segments_audio = [np.zeros(int(lead_in_sec * sr), dtype=np.float32)]
    cursor_sec = lead_in_sec
    beat_metadata = []

    tasks_spec: list[dict] = []
    for i, beat in enumerate(beats):
        beat_id = str(beat["id"])
        out_wav = beats_cache_dir / f"beat_{i:02d}_{beat_id}.wav"
        should_regen = (
            args.force
            or str(i) in force_beats
            or beat_id in force_beats
            or not out_wav.exists()
            or out_wav.stat().st_size <= 8000
        )
        if should_regen:
            edge_v = (
                args.voice
                if ("-" in args.voice and args.voice.endswith("Neural"))
                else DEFAULT_EDGE_VOICE
            )
            tasks_spec.append(
                {
                    "beat_index": i,
                    "text": beat["tts"],
                    "out_wav": out_wav,
                    "voice": str(beat.get("voice", args.voice)),
                    "edge_voice": str(beat.get("edgeVoice", edge_v)),
                    "rate": str(beat.get("rate", args.rate)),
                    "instruct": str(beat.get("ttsInstruct", base_instruct)),
                    "seed_offset": int(beat.get("seedOffset", 0)),
                }
            )

    if tasks_spec:
        engine = args.engine
        if engine == "auto":
            if is_apple_silicon_mlx_available():
                engine = "qwen3-mlx"
            elif is_qwen_tts_torch_available():
                engine = "qwen3-torch"
            else:
                engine = "edge-tts"

        if engine == "qwen3-mlx":
            synthesize_beats_qwen3(tasks_spec, args.model or DEFAULT_TTS_MODEL_MLX, sr)
        elif engine == "qwen3-torch":
            synthesize_beats_qwen3_torch(tasks_spec, args.model or DEFAULT_TTS_MODEL_TORCH, sr)
        else:
            edge_v = (
                args.voice
                if ("-" in args.voice and args.voice.endswith("Neural"))
                else DEFAULT_EDGE_VOICE
            )
            synthesize_beats_edge(tasks_spec, edge_v, args.rate, sr)

    stt_model = load_whisper_backend()

    for i, beat in enumerate(beats):
        beat_id = str(beat["id"])
        out_wav = beats_cache_dir / f"beat_{i:02d}_{beat_id}.wav"
        audio_np, _ = sf.read(str(out_wav), dtype="float32")

        dur_sec = float(len(audio_np) / sr)
        start_sec = cursor_sec
        end_sec = start_sec + dur_sec
        post_gap_sec = loop_tail_sec if (seamless_loop and i == len(beats) - 1) else breath_gap_sec
        beat_total_sec = dur_sec + post_gap_sec

        beat_start_frame = int(round(start_sec * fps))
        beat_end_frame = int(round((end_sec + post_gap_sec) * fps))
        total_beat_frames = max(1, beat_end_frame - beat_start_frame)
        samples_per_frame = max(1, int(sr / fps))

        envelope = []
        for f_idx in range(total_beat_frames):
            chunk = audio_np[f_idx * samples_per_frame : (f_idx + 1) * samples_per_frame]
            rms = float(np.sqrt(np.mean(chunk**2))) if len(chunk) > 0 else 0.0
            envelope.append(round(min(1.0, rms * 7.0), 3))

        pop_open = compute_pop_open(envelope)

        words_meta, phrases_meta, whisper_text, alignment_score = align_phrases_with_whisper(
            stt_model, str(out_wav), beat["phrases"], start_sec, beat_total_sec, fps
        )

        raw_timeline = beat.get("stageTimeline", [])
        resolved_timeline = resolve_stage_timeline(
            raw_timeline, phrases_meta, beat_start_frame, beat_end_frame
        )
        actor_pop_open = compute_actor_pop_open(pop_open, resolved_timeline)

        beat_entry = {
            "index": i,
            "id": beat_id,
            "phase": beat.get("phase", "parable"),
            **(
                {"emotionalBeat": str(beat["emotionalBeat"]).strip()}
                if beat.get("emotionalBeat")
                else {}
            ),
            "headerTitle": beat.get("headerTitle", ""),
            "headerChip": beat.get("headerChip", ""),
            "accentColor": beat.get("accentColor", "amber"),
            "ttsText": beat["tts"],
            "whisperText": whisper_text,
            "alignmentScore": alignment_score,
            "displayText": " ".join(" ".join(p) for p in beat["phrases"]),
            "startSec": round(start_sec, 3),
            "endSec": round(end_sec + post_gap_sec, 3),
            "durationSec": round(beat_total_sec, 3),
            "startFrame": beat_start_frame,
            "endFrame": beat_end_frame,
            "durationInFrames": total_beat_frames,
            "phrases": phrases_meta,
            "words": words_meta,
            "stageTimeline": resolved_timeline,
            "mouthEnvelope": envelope,
            "popOpen": pop_open,
            "actorPopOpen": actor_pop_open,
        }

        # Derive visStartFrame / visEndFrame from stageTimeline diagramModule if not explicitly set
        if "visStartFrame" in beat and "visEndFrame" in beat:
            beat_entry["visStartFrame"] = int(beat["visStartFrame"])
            beat_entry["visEndFrame"] = int(beat["visEndFrame"])
        else:
            diag_cues = [
                c
                for c in resolved_timeline
                if c.get("diagramModule") and c["diagramModule"].get("active", True)
            ]
            if diag_cues:
                beat_entry["visStartFrame"] = int(diag_cues[0]["localStartFrame"])
                beat_entry["visEndFrame"] = int(diag_cues[-1]["localEndFrame"])

        beat_metadata.append(beat_entry)
        segments_audio.append(audio_np)
        segments_audio.append(np.zeros(int(post_gap_sec * sr), dtype=np.float32))
        cursor_sec = end_sec + post_gap_sec

    if tail_out_sec > 0:
        segments_audio.append(np.zeros(int(tail_out_sec * sr), dtype=np.float32))
    full_voice = np.concatenate(segments_audio)
    tick_starts = [b["startSec"] for b in (beat_metadata[1:] if seamless_loop else beat_metadata)]
    sfx_track = synth_sfx(sr, len(full_voice), tick_starts)
    mixed = np.clip(full_voice + sfx_track, -0.98, 0.98)

    raw_master = out_dir / "voiceover_raw.wav"
    final_master = out_dir / "voiceover.wav"
    sf.write(str(raw_master), mixed, sr)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_master),
            "-af",
            "highpass=f=80,acompressor=threshold=-18dB:ratio=2.5:attack=10:release=140,loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar",
            "48000",
            str(final_master),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    raw_master.unlink(missing_ok=True)

    total_duration_sec = round(float(len(full_voice) / sr), 3)
    total_frames = int(round(total_duration_sec * fps))

    manifest = {
        "videoId": script_data.get("videoId", out_dir.name),
        "title": script_data.get("title", ""),
        "fps": fps,
        "width": 1080,
        "height": 1920,
        "totalDurationSec": total_duration_sec,
        "totalFrames": total_frames,
        "seamlessLoop": seamless_loop,
        "loopPaddingSec": {
            "leadInSec": lead_in_sec,
            "tailOutSec": loop_tail_sec if seamless_loop else round(breath_gap_sec + tail_out_sec, 3),
        },
        "cast": script_data.get("cast", []),
        "beats": beat_metadata,
    }
    if script_data.get("loopBridge"):
        manifest["loopBridge"] = script_data["loopBridge"]
    if emotional_trigger:
        manifest["emotionalTrigger"] = emotional_trigger

    timing_path = out_dir / "04_timing.json"
    timing_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    loop_label = "seamless-loop" if seamless_loop else "standard"
    print(
        f"COMPLETE: {len(beats)} beats, totalDurationSec={total_duration_sec}s "
        f"({total_frames} frames @ {fps}fps, mode={loop_label}) -> {timing_path.name}"
    )


if __name__ == "__main__":
    main()

# Step 04 — Voiceover Synthesis & Frame-Exact Timeline Compilation (`04_VoiceAndTiming`)

## Purpose
Turn the phrase-anchored storyboard (`Results/<video_id>/03_storyboard.json`) into:
1. **`Results/<video_id>/voiceover.wav`** — Broadcast-leveled (`-14 LUFS`, `-1.5 dBTP`, `48kHz`) narration synthesized locally on Apple Silicon with **Qwen3-TTS 1.7B CustomVoice (`mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit`, speaker `ryan`, locked fast YouTube Shorts `instruct`)** and mixed with subtle beat-transition ticks.
2. **`Results/<video_id>/04_timing.json`** — The frame-exact 60fps production manifest containing:
   - Word-level and phrase-level global (`startFrame`, `endFrame`) and beat-local (`localStartFrame`, `localEndFrame`) timestamps aligned via `mlx-community/whisper-base-mlx`.
   - Resolved `stageTimeline[]` cues compiled from `startPhraseIndex` / `endPhraseIndex` into contiguous 60fps `localStartFrame .. localEndFrame` windows (`0 .. durationInFrames`).
   - 60fps RMS mouth loudness envelopes (`mouthEnvelope[]`, `popOpen[]`) AND per-actor lip-sync maps (`actorPopOpen: { "<actorId>": [0|1, ...] }`) so only the Popcat marked `speaking: true` in the active cue opens its mouth on that frame.

---

## Self-Contained `uv` Environment
This folder (`Framework/04_VoiceAndTiming/`) is a self-contained Python `uv` project containing:
- `.python-version`, `pyproject.toml`, `uv.lock`, `.venv/`
- [`synthesize_voiceover.py`](../04_VoiceAndTiming/synthesize_voiceover.py) (uses local Apple Silicon `mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit` with locked speaker `ryan` and channel style prompt + `mlx-community/whisper-base-mlx` for forced word-level timestamp alignment)
- [`verify_timing.py`](../04_VoiceAndTiming/verify_timing.py)

---

## Execution Workflow

### 1. Synthesize Audio & Compile 60fps Timeline
Run `synthesize_voiceover.py` from `Framework/04_VoiceAndTiming/` via native `run_command` (`WaitMsBeforeAsync: 10000` — do not wrap in `ctx_execute`, since neural TTS + Whisper alignment takes ~30–45s and prints a short summary):

```bash
cd <skill_dir>/04_VoiceAndTiming
uv run python synthesize_voiceover.py \
  --storyboard <workspace>/Results/<video_id>/03_storyboard.json \
  --out-dir <workspace>/Results/<video_id>
```

- Individual beat WAVs are cached in `Results/<video_id>/beats_audio/beat_XX_<id>.wav`.
- Re-running the command reuses cached beat WAVs unless `--only-beats` or `--force` is passed.
- Optional flags: `--engine auto|qwen3-mlx|qwen3-torch|edge-tts`, `--model ...`, `--voice ryan`, `--instruct "..."` (when omitted, automatically selects the expressive `ryan` preset matching `03_storyboard.json`'s `emotionalTrigger`: `curiosity`, `awe`, `surprise`, `humor`, or `mild_outrage`, while honoring optional per-beat `ttsInstruct` overrides), `--seamless-loop` / `--no-seamless-loop` (auto-enabled whenever `03_storyboard.json` includes `seamlessLoop: true` or `loopBridge`, trimming lead-in to `0.04s` and final tail to `0.06s` = `~0.10s` wrap seam and suppressing the Beat-0 click so the last spoken word flows straight into Beat 0's first word), `--force` (to regenerate all beats). On Apple Silicon, `auto` uses `mlx-audio` (`mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit`) + `mlx-whisper`; on Linux/Windows (CUDA or CPU), `auto` uses the official PyPI `qwen-tts` package (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`, identical `ryan` voice) + `faster-whisper`, falling back to `edge-tts` only if neither Qwen3 backend is installed.

---

### 2. Verify Alignment, Pacing, & Contiguous Cue Coverage
Run `verify_timing.py` immediately after synthesis:

```bash
cd <skill_dir>/04_VoiceAndTiming
uv run python verify_timing.py \
  --episode-dir <workspace>/Results/<video_id>
```

What `verify_timing.py` checks:
1. **Strict YouTube Shorts Duration Ceiling (`<= 170.0s` / `2m 50s`) & Loop Seam Padding**: Fails (`STATUS: FAIL`) if `voiceover.wav` or `04_timing.json` exceeds `170.0 seconds` (`167.5s` when reserving an optional `2.5s` outro), and when `seamlessLoop: true` verifies wrap-around silence stays `<= 0.25s` so the loop seam has zero dead air.
2. **Master WAV Integrity**: Verifies `voiceover.wav` duration matches `04_timing.json` (`totalDurationSec`), sample rate is `48000 Hz`, and RMS loudness is non-silent.
3. **Whisper Alignment Recall (`alignmentScore`)**: Flags any beat where `mlx-whisper` heard fewer than `72%` of the expected display tokens or where speech pacing (`wordsPerSec`) falls outside `1.2 .. 4.9 wps` (catching neural TTS hallucinations, cutoffs, or trailing silence).
4. **Monotonic Anti-Flicker Caption Windows**: Verifies every word and phrase has `startFrame < endFrame` with zero overlaps.
5. **Contiguous `stageTimeline` Coverage**: Verifies Cue `0` starts at `localStartFrame = 0`, consecutive cues touch seamlessly (`cue[k].localStartFrame == cue[k-1].localEndFrame`), and the final cue ends at `beat.durationInFrames`.

---

### 3. Selective Single-Beat Re-Synthesis (If Flagged)
If `verify_timing.py` returns `STATUS: WARN` and flags specific beats (e.g., Beat `4` had a TTS stumble or low `alignmentScore`), you do **not** need to re-synthesize the entire video:
1. Optionally tweak `"seedOffset": 10` (or simplify a tongue-twister in `"tts"`) on that beat in `03_storyboard.json`.
2. Re-synthesize **only** the flagged beat(s) using `--only-beats`:
   ```bash
   cd <skill_dir>/04_VoiceAndTiming
   uv run python synthesize_voiceover.py \
     --storyboard <workspace>/Results/<video_id>/03_storyboard.json \
     --out-dir <workspace>/Results/<video_id> \
     --only-beats 4
   ```
3. Re-run `verify_timing.py` to confirm `STATUS: PASS`.

---

## Output Schema (`Results/<video_id>/04_timing.json`)

Each beat inside `beats[]` in `04_timing.json` provides both **global frames** (for root-level components like `SmoothCaption`) and **beat-local frames** (`0 .. durationInFrames`, for scene components mounted inside `<Sequence from={beat.startFrame} durationInFrames={beat.durationInFrames}>`):

```json
{
  "index": 0,
  "id": "beat_01_hook",
  "phase": "hook",
  "headerTitle": "THE $1 MILLION SCRIBBLE",
  "headerChip": "THE HOOK",
  "accentColor": "gold",
  "ttsText": "Bob the Popcat just paid one million dollars for a banana taped to a cardboard box.",
  "whisperText": "Bob the Popcat just paid one million dollars for a banana taped to a cardboard box.",
  "alignmentScore": 1.0,
  "displayText": "Bob the Popcat just paid $1,000,000 for a banana taped to a cardboard box.",
  "startSec": 0.15,
  "endSec": 4.95,
  "durationSec": 4.8,
  "startFrame": 9,
  "endFrame": 297,
  "durationInFrames": 288,
  "phrases": [
    {
      "phraseIndex": 0,
      "text": "Bob the Popcat just paid $1,000,000",
      "startFrame": 9,
      "endFrame": 156,
      "localStartFrame": 0,
      "localEndFrame": 147,
      "words": [...]
    }
  ],
  "stageTimeline": [
    {
      "cueIndex": 0,
      "startPhraseIndex": 0,
      "endPhraseIndex": 0,
      "startFrame": 9,
      "endFrame": 156,
      "localStartFrame": 0,
      "localEndFrame": 147,
      "durationInFrames": 147,
      "activeSpeakerIds": ["bob"],
      "actors": [...],
      "propsAndCallouts": [...],
      "diagramModule": null
    }
  ],
  "mouthEnvelope": [0.0, 0.34, ...],
  "popOpen": [0, 1, ...],
  "actorPopOpen": {
    "bob": [0, 1, ...]
  }
}
```

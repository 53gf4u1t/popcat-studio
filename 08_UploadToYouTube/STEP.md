# Step 08 — Prepare YouTube Studio Upload Package (`08_UploadToYouTube`)

## Purpose
Prepare all YouTube Studio upload fields (`title`, viewer-facing `description`, `chapters`, `tags`, `category`, and file paths) for the **Bob the Popcat** YouTube channel (`@bobthepopcat101`) and save them in `Results/<video_id>/08_youtube_upload.json` for manual upload via the `Results/` Clipboard Export TUI:

1. **DO NOT Attempt API Upload or Publish**:
   - Step 08 must **never** attempt to upload or publish the video via API.
   - Instead, it pre-writes every field the user needs into `Results/<video_id>/08_youtube_upload.json` right alongside `final_video.mp4` and `thumbnail.png`.
2. **Short Mobile-Proof Titles (`<= 55 chars`), Emotional Hooks, & Search-Optimized Descriptions**:
   - Titles must be concise (`<= 52–55 chars`, `5–9 words`), blending the episode's immediate emotional trigger (`curiosity`, `awe`, `surprise`, `humor`, or `mild_outrage`) with search-friendly keywords so they never get cut off on the mobile Shorts feed (e.g., `"The Glitch That Made a $24 Million Book"`, `"Why the 'NULL' License Plate Costs Thousands in Fines"`).
   - Descriptions include the viewer hook, a 2-sentence search-keyword summary of the real-world event/mechanism, a Like & Subscribe CTA sentence (`"If you enjoyed this story, hit Like and Subscribe to Bob the Popcat (@bobthepopcat101) for more animated stories about bizarre loopholes, broken math, and hidden financial glitches!"`), followed by chapters, references, and hashtags.
   - All text in `title`, `titleOptions`, `description`, `tags`, and `tagsCommaSeparated` must be 7-bit printable ASCII (`0x20..0x7E` plus `\n`) with zero emojis or angle brackets (`<` / `>`).
3. **Interactive Clipboard Export & Archive TUI (`popcat export` / `uv run popcat export`)**:
   - Launches the Catppuccin Mocha TUI against the OS app data `Results/` folder (`~/Library/Application Support/popcat-studio/Results` on macOS, `~/.local/share/popcat-studio/Results` on Linux, `%LOCALAPPDATA%\popcat-studio\Results` on Windows).
   - Automatically archives episode folders idle for >1 day into `.tar.zst` (`zstd -19`). Press `t`/`d`/`g`/`a`/`p` to copy active metadata fields, `Enter` to unarchive an archived `.tar.zst` entry (no-op on active entries), and `x` / `Delete` to permanently delete an episode folder or archive.

---

## Prerequisites
- `Results/<video_id>/07_release_info.json` exists, has `"status": "PASS"`, and satisfies `"durationSec" <= 170.0` (`2m 50s`).
- `Results/<video_id>/final_video.mp4` and `Results/<video_id>/thumbnail.png` exist.

---

## Execution Workflow

### 1. Run `upload_to_youtube.py` & `validate_step_output.py --step 08`
Execute [`upload_to_youtube.py`](../08_UploadToYouTube/upload_to_youtube.py) followed immediately by [`validate_step_output.py`](../validate_step_output.py):

```bash
python3 <skill_dir>/08_UploadToYouTube/upload_to_youtube.py \
  --episode-dir <workspace>/Results/<video_id> && \
python3 <skill_dir>/validate_step_output.py \
  --step 08 --episode-dir <workspace>/Results/<video_id>
```

> **STRICT OWNERSHIP RULE**: `08_youtube_upload.json` is 100% owned by `upload_to_youtube.py`. **NEVER** manually edit `08_youtube_upload.json` with ad-hoc scripts, and **NEVER** patch `upload_to_youtube.py` to accept hallucinated upstream key names. If `upload_to_youtube.py` raises a `SCHEMA VIOLATION` (e.g., on `02_research_and_ideation.json`), fix the upstream JSON file to match the canonical Step 02 schema (`validate_step_output.py --step 02`) and re-run `upload_to_youtube.py`.

---

## Output Verification & Final Reply
1. Confirm `validate_step_output.py --step 08` (or `uv run popcat pack <workspace>/Results/<video_id>`) prints `SCHEMA VALIDATION PASS` and `Results/<video_id>/08_youtube_upload.json` has `"status": "READY_FOR_MANUAL_UPLOAD"`, populated `CHAPTERS` + `REAL-WORLD REFERENCES`, and 100% pure 7-bit ASCII characters.
2. **Always display the upload fields directly in the final response** (for fast copy-paste without launching the TUI):
   - Exact file paths for `final_video.mp4` and `thumbnail.png`
   - Verbatim **Title**, full **Description**, and **Tags** (`tagsCommaSeparated`) from `08_youtube_upload.json` in clean copyable fenced code blocks
   - Optional `uv run popcat export` / `uv run export` command for browsing episodes in the Catppuccin Mocha TUI.

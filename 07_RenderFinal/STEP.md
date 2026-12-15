# Step 07 — Final Master Render, Stream Verification, & Workspace Cleanup (`07_RenderFinal`)

## Purpose
Compile the approved episode into a broadcast-ready `1080×1920` 60fps H.264/AAC master video (`Results/<video_id>/final_video.mp4`), extract `Results/<video_id>/thumbnail.png`, verify the output streams via `ffprobe`, write `Results/<video_id>/07_release_info.json`, and **clean all temporary episode files out of `Framework/05_BuildScenes/`** so `Framework/` stays 100% pristine.

---

## Execution Workflow

### 1. Run Master Render & Verification
Execute [`render_final.py`](../07_RenderFinal/render_final.py) via `run_command` (do **not** wrap full-video H.264 rendering inside `ctx_execute`, which has a 120s sandbox timeout):

```bash
python3 <skill_dir>/07_RenderFinal/render_final.py \
  --episode-dir <workspace>/Results/<video_id>
```

What `render_final.py` does automatically:
1. **Checks Step 06 Approval**: Verifies `Results/<video_id>/06_continuity_review.json` has `"verdict": "APPROVED"`.
2. **Mounts & Typechecks Episode (Seamless Loop or Optional Outro)**:
   - When `04_timing.json` has `"seamlessLoop": true` (default for new episodes), runs `05_BuildScenes/assemble_episode.py --seamless-loop` with **zero outro card (`outro_frames = 0`)**, continuous wrap-around BGM (voice-sidechain-ducked `+24 dB` below speech, no fade-out dead air), and suppressed Frame-0 `"pop!"` so the final spoken clause loops invisibly back into `Beat 0` (`>100%` APV).
   - For legacy episodes (or when `--outro-sec 2.5` is explicitly passed), runs `assemble_episode.py --include-outro --outro-frames 150` to append the templated `2.5s` `<LikeSubscribeOutro />` card with celebratory BGM swell, 4 Popcat `"pop!"` mouth-pops, and smooth `0.6s` fade-out.
   - Verifies `tsc --noEmit`.
3. **Renders Master MP4 (`final_video.mp4`)**:
   - Codec: H.264 (`--crf=18`, `yuv420p`) + AAC audio (`192k`, `48kHz`) at `1080×1920` @ `60fps` (seamless loop by default when `seamlessLoop: true`, or with optional `--outro-sec 2.5` outro card).
4. **Extracts Thumbnail (`thumbnail.png`)**:
   - Renders the peak hook frame (or custom `--thumbnail-frame <N>`) to `Results/<video_id>/thumbnail.png`.
5. **Verifies Master Output & Strict `< 2m 50s` (`170.0s`) Shorts Limit via `ffprobe` (By Code)**:
   - Confirms exact `1080×1920` resolution, presence of both video and audio streams, and duration matching `04_timing.json`.
   - **Code-Enforced Duration Gate (`<= 170.0s` / `2m 50s`)**: Verifies by code that `durationSec <= 170.0` (a 10-second safety buffer under YouTube Shorts' strict 3-minute / `180.0s` limit).
   - **Mandatory Rollback to Step 05 $\rightarrow$ Step 06 on Duration Violation**: If `durationSec > 170.0s`, `render_final.py` automatically overwrites `06_continuity_review.json` with `"verdict": "NEEDS_REASSESSMENT_AFTER_DURATION_TRIM"`, records `"status": "FAIL"` in `07_release_info.json`, and exits non-zero. You **MUST** return to Step 05 (`05_BuildScenes`) (and Step 03/04 if audio trimming is required) to tighten the episode under `2m 50s`, and then **MUST proceed back through Step 06 (`06_VisualQA`)**—never skipping Step 06, because all modified scenes must be reassessed for cross-scene continuity—before running Step 07 again.
   - Writes `Results/<video_id>/07_release_info.json` with chapter timestamps and stream metadata.
6. **Self-Cleans `Framework/05_BuildScenes/`**:
   - Removes `src/active_episode/`, `src/scenes_bridge/`, and `public/voiceover.wav` so `Framework/` contains zero leftover episode artifacts.

---

## Final Episode Deliverables in `Results/<video_id>/`
When Step 07 completes, `Results/<video_id>/` contains the complete, self-contained production archive:
- `01_topic_candidates.json`, `01_critic_ranking.json`, `01_topic.json`
- `02_research_and_ideation.json`, `02_critic_review.json`
- `03_storyboard.json`, `03_critic_review.json`
- `04_timing.json`, `04_verification.json`, `voiceover.wav`, `beats_audio/`
- `scenes/Scene00.tsx .. SceneNN.tsx`, `scenes/index.tsx`
- `qa/scene_00/ .. qa/scene_NN/`, `qa/episode_continuity/`, `06_continuity_review.json`
- **`final_video.mp4`**, **`thumbnail.png`**, and **`07_release_info.json`**

---

## Next Step
Proceed to **Step 08 (`08_UploadToYouTube`)** ([`../08_UploadToYouTube/STEP.md`](../08_UploadToYouTube/STEP.md)) to generate `Results/<video_id>/08_youtube_upload.json` with all pre-written pure-ASCII YouTube Studio fields (`title`, `description`, `chapters`, `tags`) ready for manual upload via `cd <workspace>/Results && uv run export`.

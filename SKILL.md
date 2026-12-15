---
name: popcat-studio
description: >-
  End-to-end 8-step multi-agent pipeline for producing animated Popcat
  educational YouTube Shorts (1080x1920 @ 60fps, ~60-85s) from topic discovery
  to a verified master MP4 and YouTube Studio upload package.
  Use when the user asks to create, produce, or continue a Popcat YouTube video,
  or run any step from 01_ChooseTopic through 08_UploadToYouTube.
---

# Popcat Studio

Produce high-retention animated **Popcat** YouTube Shorts (`1080×1920` @ `60fps`, **`~60–85s` / `1:00–1:25` sweet spot**, `130–185` spoken words across `6–8` scenes, strictly under `170.0s`) from blank-slate topic discovery to a verified master MP4 (`<workspace>/Results/<video_id>/final_video.mp4`) and a pure-ASCII YouTube Studio upload package (`08_youtube_upload.json`, browsable via `uv run popcat-export`).

---

## 1. Portable Paths & Workspace Hygiene

- **`<skill_dir>`**: The directory containing this `SKILL.md` file (e.g. `~/.agents/skills/popcat-studio` or a cloned `popcat-studio` repo). Resolve all scripts and prompt templates relative to `<skill_dir>`.
- **`<results_dir>`** (referred to as `<workspace>/Results` in step commands): Episode outputs are stored by default in the OS-standard application data directory—never inside `<skill_dir>/`:
  - **macOS**: `~/Library/Application Support/popcat-studio/Results`
  - **Linux**: `${XDG_DATA_HOME:-~/.local/share}/popcat-studio/Results`
  - **Windows**: `%LOCALAPPDATA%\popcat-studio\Results`
  - Run `python3 <skill_dir>/01_ChooseTopic/list_past_topics.py` (or `popcat doctor --json`) to inspect the exact resolved `resultsDir`. Users may still override it with `--results-dir` or `POPCAT_RESULTS_DIR`, and channel branding with `POPCAT_CHANNEL_NAME` / `POPCAT_CHANNEL_HANDLE`.
- **Hygiene**: Never write temporary episode files inside `<skill_dir>/` or leave mounted Remotion build artifacts inside `05_BuildScenes/`.
- **Cross-Platform Runtime**:
  - **Voiceover & Alignment (`04_VoiceAndTiming`)**: Uses the exact same **Qwen3-TTS 1.7B CustomVoice (`ryan`)** voice on every OS via `--engine auto`: `mlx-audio` + `mlx-whisper` on macOS Apple Silicon, and official PyPI `qwen-tts` (PyTorch CUDA/CPU) + `faster-whisper` on Linux/Windows (with `--engine edge-tts` available as an optional low-RAM fallback).
  - **Typography (`05_BuildScenes`)**: `src/theme.ts` automatically loads `Plus Jakarta Sans` and `JetBrains Mono` via `@remotion/google-fonts` so headless Linux containers render crisp text without missing-font boxes (on air-gapped Linux hosts, install `fonts-dejavu-core` or `fonts-noto-core`).

---

## 2. How the Main Agent Orchestrates Subagents

You (the Main Agent) are the **Executive Producer & Pipeline Controller**:
1. **Read Before Acting**: Before starting any step `0N`, **always read that step's `STEP.md` and `prompts/*.md` files inside `<skill_dir>/0N_.../` first**.
2. **Subagent Capabilities**:
   - Delegate proposer, researcher, director, scene builder, and critic roles to subagents that have **web search, file read/write, and shell execution** capabilities (never use a read-only offline subagent for steps that require web research, file writing, or Remotion frame rendering). On Antigravity, use `TypeName: "self"` (or `define_subagent` with write tools enabled); on Claude Code / Codex / OpenCode / Freebuff, use your host's equivalent writable subagent tool.
3. **The Critic Gate & Strict Canonical Schema Gate Are Mandatory**:
   - Every creative and visual step is gated by **both** a dedicated **Critic Subagent** (`prompts/*critic.md`) **and** our code-level canonical schema validator [`validate_step_output.py`](./validate_step_output.py) (`python3 <skill_dir>/validate_step_output.py --step <01|02|03|08> --episode-dir <workspace>/Results/<video_id>`).
   - **NEVER Patch Downstream Scripts to Accommodate Hallucinated Keys, and NEVER Hand-Edit Script-Generated JSONs**:
     - Subagents MUST follow the exact canonical JSON keys defined in `prompts/*.md` and enforced by `validate_step_output.py`. If a subagent invents non-canonical keys (e.g., `case`/`verifiedFacts` instead of `topic`/`detail`/`source`, or `id`/`position` instead of `actorId`/`x`/`y`/`scale`/`facing`/`accessories`), fix the offending JSON to match the convention—**NEVER** add fallback key aliases to `Framework/*.py`!
     - Script-generated artifacts (`04_timing.json`, `07_release_info.json`, `08_youtube_upload.json`) are **100% owned by their generator scripts** (`synthesize_voiceover.py`, `render_final.py`, `upload_to_youtube.py`). **NEVER** manually overwrite or ad-hoc patch `08_youtube_upload.json`—fix any upstream schema defect and re-run `upload_to_youtube.py`.
   - Never advance to the next step until `validate_step_output.py` outputs `SCHEMA VALIDATION PASS` and the step's Critic Subagent outputs `"verdict": "APPROVED"` (or the step's verification script outputs `PASS`).

---

## 3. Core Storytelling & Visual Pillars (Enforced Across All 8 Steps)

- **High-Retention Shorts Sweet Spot (`~60–85s` / `130–185 words` Target, `<= 205 words` Critic Cap, `<= 170.0s` Hard Safety Cap)**:
  - YouTube Shorts has a strict **3-minute (`180.0s`)** maximum (`<= 170.0s` enforced by code in Step 04 & Step 07).
  - **Target Sweet Spot**: **`~60–85 seconds` (`1:00–1:25`, `~130–185 spoken words` across `6–8` scenes, Critic ceiling `205 words`)**—giving Bob's explanation + visual diagrams `~40–55s` to shine while keeping Average Percentage Viewed in the `80–100%` Shorts breakout zone.
  - Enforced **by code** in both Step 04 (`verify_timing.py`) and Step 07 (`render_final.py`). If Step 07 detects `durationSec > 170.0s`, it fails by code and automatically invalidates `06_continuity_review.json`, forcing the workflow to return to Step 05 (`05_BuildScenes`) and **proceed back through Step 06 (`06_VisualQA`)** (never skipping Step 06) before Step 07 can run again.
- **Recurring Lead Character**: **Bob** is always our main Popcat. Secondary Popcats use simple everyday names (**David, Kevin, Max, Alice**)—never use `"Bob aka Real Person"` dual-naming.
- **Immediate Emotional Triggers (NEVER Passive Information Delivery!)**:
  - High-performing Shorts spark an immediate visceral reaction—**`curiosity`** (*"Wait—how does that even work?!"*), **`awe`** (*"No way, that's mind-blowing!"*), **`surprise`** (*"It's the exact opposite of what I assumed!"*), **`humor`** (*"Wait, somebody actually pulled that off?!"*), or **`mild_outrage`** (*"They're really allowed to do that to us?!"*)—within the first `3 seconds`, rather than passively explaining trivia like a textbook or documentary.
  - Lock an explicit `emotionalTrigger` + `viewerReactionTarget` in Step 01, design a 3-beat `emotionalArc` (`openingSpike` $\rightarrow$ `midStoryTurn` $\rightarrow$ `payoffSpike`) in Step 02, carry per-beat `emotionalBeat` (and trigger-matched Qwen3-TTS `ryan` vocal energy) through Steps 03–04, and visually amplify the reaction in Step 05 via expressive Popcat body kinematics, accessory pops, and impact SFX.
- **Natural 3-Part Story Flow, 3-Second Cold Open Law, & Thought/Emotion Writing (NEVER Force Canned Templates!)**:
  - **3-Second Real-World Cold Open (`Beat 0` / `Scene00`)**: `Beat 0` (`12–20 spoken words` max, `<= 6.0s`) opens immediately on the **real-world** absurdity/phenomenon matching the title, with **Giant Center-Stage Hero Bob (`>= 420px`) + ONE non-overlapping Top Hook Scoreboard (`y = 140..390` or `<StageHeader>` at `y = 0..380`)** from Frame 0, followed naturally by the genuine human disbelief question (*how/why does that even work?*).
  - **Organic Bridge into Bob's World & Visual Breakdown (`~40–55s`)**: Glide smoothly into **Bob's** everyday setup so Bob's thoughts, emotions, and `1–2` crisp animated visual/diagram pop-ins unpack *how/why* the mechanism works—**strictly banning robotic catchphrases** (`never` copy-paste stock slogans like `"Let's test it on Bob"` or `"Watch Bob try it"`).
  - **Unspoiled Real-World Kicker & Seamless End-to-Start Loop (`~10–15s`, APV > 100%)**: Close by snapping back to reality with a **fresh real-world twist, consequence, or scale** held back from `Beat 0` (zero story repetition!)—and end the final spoken line on an **open grammatical & prosodic bridge** (`,`, `—`, or continuing clause, never a dead-stop period or verbal `"Like and subscribe!"` outro) that flows seamlessly back into `Beat 0`'s very first word! Because Step 04 trims wrap-around silence to `~0.10s` (`0.04s` lead-in + `0.06s` tail-out), Step 05 keeps BGM continuous across the wrap seam (`seamlessLoop: true`), and Step 07 omits the outro card by default when `seamlessLoop: true`, viewers seamlessly loop past 100% APV.
  - **Visuals Show the Physical Action; Words Reveal Thoughts, Emotions, & Sharp Info**: Never waste spoken words narrating physical movements or dialogue setup that the animation already shows (*"Bob walks up to the counter, looks at David, and says..."*). Every sentence in the script must express **internal thoughts/scheming, emotional turns (smugness, greed, panic, realization), or crisp, straight-to-the-point information**.
- **Popcat Physical Acting (NO Stick Arms or Paws)**:
  - Popcat is an armless sprite: **never draw stick arms or cartoon paws on Popcat**.
  - Convey holding, throwing, picking up, and eating through **Popcat's body kinematics (leaning, rotating, lunging, squash-and-stretch, hopping, rapid jaw chomping)** and **the object's socket placement (`heldProp`), rotation, and `<PropFlight>` trajectories**.
- **Clean Stage Choreography, Mobile Safe Zones, & Anti-Wall-of-Text Rule**:
  - Diagrams (`y = 390..1150`) only pop in when needed while the cats duck down (`center y = 1260..1380`, badge bottom `<= 1560`) or step aside, then exit so the cats reclaim the stage. All stage elements stay strictly above `y = 1560` so they never collide with `SmoothCaption` (`bottom: 224`, `y = 1620..1700`), which sits cleanly above YouTube Shorts' mobile bottom overlay (`y = 1715..1920`).
  - **One Focal Visual Rule**: Never stack a top dashboard card AND a bottom ledger/table card in the same frame, and never fill empty canvas space with extra pill rows or summary tables. Keep on-screen text density under `6–8` short labels/badges at any instant so the viewer watches an animated Popcat story, not a crowded financial spreadsheet.
  - Never render slide counters (`01/12`), chapter pills, bottom progress bars, or paragraph callouts repeating the voiceover.

---

## 4. The 8-Step Production Runbook

### Step 01 — Choose Topic (`01_ChooseTopic`)
1. Read [`01_ChooseTopic/STEP.md`](./01_ChooseTopic/STEP.md).
2. Run [`01_ChooseTopic/list_past_topics.py`](./01_ChooseTopic/list_past_topics.py) to get existing episode topics in `Results/` so zero duplicates are proposed.
3. Spawn the **Proposer Subagent** using [`01_ChooseTopic/prompts/proposer.md`](./01_ChooseTopic/prompts/proposer.md). Its **very first 2–3 web searches MUST query today's/this week's actual news and headlines** for fresh entropy seeds; **after** those initial news searches, it is free to search for anything it decides to develop and verify 5 distinct topic + Popcat parable candidates (`01_topic_candidates.json`).
4. Spawn the **Critic Subagent** using [`01_ChooseTopic/prompts/critic.md`](./01_ChooseTopic/prompts/critic.md) to audit and rank all 5 options (`01_critic_ranking.json`).
5. Save Rank #1 to `Results/<video_id>/01_topic.json` (re-running if Rank #1 scored `< 75/100`), and run `python3 <skill_dir>/validate_step_output.py --step 01 --episode-dir <workspace>/Results/<video_id>`.

---

### Step 02 — Research & Story Ideation (`02_ResearchAndIdeation`)
1. Read [`02_ResearchAndIdeation/STEP.md`](./02_ResearchAndIdeation/STEP.md).
2. Spawn the **Researcher & Story Ideator Subagent** using [`02_ResearchAndIdeation/prompts/researcher_ideator.md`](./02_ResearchAndIdeation/prompts/researcher_ideator.md) to conduct deep factual web research alongside scene-by-scene Popcat parable ideation (`Results/<video_id>/02_research_and_ideation.json`), then run `python3 <skill_dir>/validate_step_output.py --step 02 --episode-dir <workspace>/Results/<video_id>`.
3. Spawn the **Step 02 Critic Subagent** using [`02_ResearchAndIdeation/prompts/critic.md`](./02_ResearchAndIdeation/prompts/critic.md) to audit `02_research_and_ideation.json` and write `Results/<video_id>/02_critic_review.json` (the Critic must **never** edit `02_research_and_ideation.json` directly). If `"verdict": "NEEDS_REVISION"` or `validate_step_output.py --step 02` fails, message the Researcher/Ideator to apply the fixes and re-audit until both pass.

---

### Step 03 — Script & Director Storyboard (`03_ScriptAndStoryboard`)
1. Read [`03_ScriptAndStoryboard/STEP.md`](./03_ScriptAndStoryboard/STEP.md).
2. Spawn the **Director Subagent** using [`03_ScriptAndStoryboard/prompts/director.md`](./03_ScriptAndStoryboard/prompts/director.md) to transform `02_research_and_ideation.json` into `Results/<video_id>/03_storyboard.json` with prosody-engineered phonetic `tts` (breath-line sentences `<= 22 words`, intentional em-dashes `—` and ellipses `...`, zero raw symbols), display `phrases`, a verified end-to-start `loopBridge` (`seamlessLoop: true`), and a phrase-anchored `stageTimeline[]` for every beat, then run `python3 <skill_dir>/validate_step_output.py --step 03 --episode-dir <workspace>/Results/<video_id>`.
3. Spawn the **Step 03 Critic Subagent** using [`03_ScriptAndStoryboard/prompts/critic.md`](./03_ScriptAndStoryboard/prompts/critic.md) to audit the storyboard and write `Results/<video_id>/03_critic_review.json` (the Critic must **never** edit `03_storyboard.json` directly). If `"verdict": "NEEDS_REVISION"` or `validate_step_output.py --step 03` fails, message the Director to apply all required fixes and re-audit until both pass.

---

### Step 04 — Voiceover Synthesis & 60fps Timeline Compilation (`04_VoiceAndTiming`)
1. Read [`04_VoiceAndTiming/STEP.md`](./04_VoiceAndTiming/STEP.md).
2. Run [`04_VoiceAndTiming/synthesize_voiceover.py`](./04_VoiceAndTiming/synthesize_voiceover.py) via `uv run` inside `<skill_dir>/04_VoiceAndTiming/` (uses local Apple Silicon `mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit`, locked speaker `ryan` & fast YouTube Shorts style prompt + `mlx-community/whisper-base-mlx` forced word alignment; auto-trims wrap-around silence to `~0.10s` and suppresses the Beat-0 click when `seamlessLoop: true`) to generate `Results/<video_id>/voiceover.wav` and compile `Results/<video_id>/04_timing.json` (with resolved 60fps `stageTimeline[]` frames and per-character `actorPopOpen` mouth maps).
3. Run [`04_VoiceAndTiming/verify_timing.py`](./04_VoiceAndTiming/verify_timing.py) via `uv run`. If any beat is flagged in `04_verification.json`, re-synthesize only the flagged beats with `--only-beats <indices>` until verification passes.

---

### Step 05 — Parallel Per-Scene Remotion Building & Visual Critique (`05_BuildScenes`)
1. Read [`05_BuildScenes/STEP.md`](./05_BuildScenes/STEP.md) and [`05_BuildScenes/REMOTION_MODULES.md`](./05_BuildScenes/REMOTION_MODULES.md).
2. **Mandatory Pre-Flight Doc Lookup**: Fetch/search `https://www.remotion.dev/docs/api` (and relevant `@remotion/*` module docs) before launching Scene Builders so you can brief each Scene Builder on the exact `@remotion/*` modules (`@remotion/sfx`, `@remotion/shapes`, `@remotion/paths`, `@remotion/motion-blur`, `@remotion/noise`, `@remotion/layout-utils`, `@remotion/animation-utils`, `@remotion/transitions`) and `@framework` primitives (`<StageActor>`, `heldProp`, `actionPose`, `getPopcatSockets`, `<PropFlight>`, `<SfxCue>`) best suited for its beat.
3. **Single-Wave Parallel Per-Scene Loop (`1 Builder + 1 Critic per Scene`, All `6–8` Scenes at Once)**:
  - Launch **ALL `N` Scene Builder Subagents (`00 .. N-1`) in ONE single parallel wave** ([`05_BuildScenes/prompts/scene_builder.md`](./05_BuildScenes/prompts/scene_builder.md)) to write `Results/<video_id>/scenes/SceneXX.tsx` and render isolated keyframe PNGs via [`05_BuildScenes/render_scene_frames.py`](./05_BuildScenes/render_scene_frames.py) (which uses an automatic filesystem lock so Builders write code in parallel without Chromium contention; explicitly pass `<skill_dir>/05_BuildScenes/src/index.tsx` in every Builder prompt so none probe nonexistent `Framework/video_template/` paths).
  - Pair each scene with a dedicated **Per-Scene Visual & Code Critic Subagent** ([`05_BuildScenes/prompts/scene_critic.md`](./05_BuildScenes/prompts/scene_critic.md)) that **visually inspects every rendered PNG (`read_file`) AND reviews `SceneXX.tsx` line-by-line**, complaining non-stop until `Results/<video_id>/qa/scene_XX/critic_review.json` has `"verdict": "APPROVED"`.
4. Once all scenes `00 .. N-1` are approved, run [`05_BuildScenes/assemble_episode.py`](./05_BuildScenes/assemble_episode.py) to generate `Results/<video_id>/scenes/index.tsx` and verify full-episode TypeScript compilation.

---

### Step 06 — Full-Episode Visual & Cross-Scene Continuity QA (`06_VisualQA`)
1. Read [`06_VisualQA/STEP.md`](./06_VisualQA/STEP.md).
2. Run [`06_VisualQA/render_continuity_strip.py`](./06_VisualQA/render_continuity_strip.py) to render `start`, `mid`, and `end` `1080×1920` stills across all scenes in the assembled episode (`Results/<video_id>/qa/episode_continuity/`).
3. Spawn the **Full-Episode Continuity Critic Subagent** ([`06_VisualQA/prompts/continuity_critic.md`](./06_VisualQA/prompts/continuity_critic.md)) to visually inspect all boundary frames and cross-check `Scene00.tsx .. SceneNN.tsx` for cast/accessory consistency, recurring prop continuity across scenes, cut geometry, and SFX spacing (`Results/<video_id>/06_continuity_review.json`).
4. If any cross-scene mismatch is flagged, wake the affected Scene Builder(s) to align their props/cast, re-render, and re-verify until `06_continuity_review.json` has `"verdict": "APPROVED"`.

---

### Step 07 — Final Master Render, Verification, & Cleanup (`07_RenderFinal`)
1. Read [`07_RenderFinal/STEP.md`](./07_RenderFinal/STEP.md).
2. Run [`07_RenderFinal/render_final.py`](./07_RenderFinal/render_final.py) via `run_command` (do not run full-video encoding inside `ctx_execute`'s 120s sandbox; `render_final.py` automatically mounts the episode's `bgmMood` channel backing track with voice-sidechain ducking, and in `seamlessLoop: true` mode renders an unbroken end-to-start loop with continuous BGM and zero outro card—or pass `--outro-sec 2.5` to append the optional `2.5s` `<LikeSubscribeOutro />` card):
   ```bash
   python3 <skill_dir>/07_RenderFinal/render_final.py \
     --episode-dir <workspace>/Results/<video_id>
   ```
3. **Code-Enforced Duration Gate (`<= 170.0s` / `2m 50s`)**: `render_final.py` verifies by code that `final_video.mp4` is strictly `<= 170.0 seconds` (`2 minutes 50 seconds`). If the video exceeds `170.0s`, `render_final.py` automatically marks `06_continuity_review.json` as `"NEEDS_REASSESSMENT_AFTER_DURATION_TRIM"` and exits with an error—you **MUST** tighten the episode, update the scenes in **Step 05 (`05_BuildScenes`)**, and **proceed back through Step 06 (`06_VisualQA`)** (do NOT skip Step 06, because all scene changes must be reassessed in Step 06) before re-running Step 07.
4. Confirm `Results/<video_id>/07_release_info.json` reports `"status": "PASS"` (`durationSec <= 170.0`) and that `Results/<video_id>/final_video.mp4` and `Results/<video_id>/thumbnail.png` are generated while `Framework/05_BuildScenes/` is cleaned of all temporary episode mounts.

---

### Step 08 — Prepare YouTube Studio Upload Package (`08_UploadToYouTube`)
1. Read [`08_UploadToYouTube/STEP.md`](./08_UploadToYouTube/STEP.md).
2. **DO NOT attempt API upload or publish, NEVER hand-edit `08_youtube_upload.json` outside `upload_to_youtube.py`, and NEVER use non-ASCII characters or emojis in `title`, `description`, or `tags`.** Run [`08_UploadToYouTube/upload_to_youtube.py`](./08_UploadToYouTube/upload_to_youtube.py) followed by `validate_step_output.py --step 08` to generate and verify `Results/<video_id>/08_youtube_upload.json`:
   ```bash
   python3 <skill_dir>/08_UploadToYouTube/upload_to_youtube.py \
     --episode-dir <workspace>/Results/<video_id> && \
   python3 <skill_dir>/validate_step_output.py \
     --step 08 --episode-dir <workspace>/Results/<video_id>
   ```
3. Confirm `Results/<video_id>/08_youtube_upload.json` reports `"status": "READY_FOR_MANUAL_UPLOAD"`.
4. **Mandatory Final Reply Format (Instant Copy-Paste in Chat)**:
   - After Step 08 passes, **ALWAYS include the exact upload fields verbatim in your final reply message** (do NOT truncate or summarize the description—print the full text from `08_youtube_upload.json` in copyable fenced code blocks so the user can upload immediately without needing to launch the CLI/TUI):
     - **Video:** `<workspace>/Results/<video_id>/final_video.mp4`
     - **Thumbnail:** `<workspace>/Results/<video_id>/thumbnail.png`
     - **Title:** verbatim `title` inside a fenced ```text block
     - **Description:** verbatim full `description` (with `CHAPTERS` and `REAL-WORLD REFERENCES`) inside a fenced ```text block
     - **Tags:** verbatim `tagsCommaSeparated` inside a fenced ```text block
   - At the end, optionally note `uv run popcat export` (or `uv run export`) for browsing past episodes in the TUI.

---

## 5. Unified `popcat` CLI (For Agents & Humans)

All pipeline scripts are also exposed through one consistent CLI (`uv run popcat <command>`, supporting `--json` on every non-interactive command):
- `popcat doctor [--json]` — verify `python3`, `uv`, `bun`, `ffmpeg`, `ffprobe`, TTS/Whisper backend, and clipboard
- `popcat topics [--results-dir DIR] [--json]` — list past episode topics before Step 01
- `popcat status <episode|latest> [--json]` — show Step `01`..`08` completion checklist and `nextStep`
- `popcat validate <01|02|03|08> <episode_dir> [--json]` — enforce canonical JSON schema
- `popcat voice <episode_dir> [--engine auto|qwen3-mlx|edge-tts] [--only-beats ...] [--json]` — run Step 04 synthesis + verification
- `popcat preview <episode_dir> (--scene N | --continuity) [--json]` — render Step 05 scene PNGs or Step 06 continuity strip
- `popcat assemble <episode_dir> [--json]` — run Step 05 assembly + TypeScript check
- `popcat render <episode_dir> [--json]` — run Step 07 master MP4 render + `ffprobe` check
- `popcat pack <episode_dir> [--json]` — run Step 08 metadata packaging + schema validation
- `popcat list [--status ready|draft|archived|all] [--json]` / `popcat show <episode|latest> [--field title|description|tags|chapters|paths] [--json]`
- `popcat copy <episode|latest> [title|description|tags|mp4|all]` / `popcat export [--archive-days N] [--no-archive]` (Catppuccin Mocha TUI with zstd-19 auto-archiving, `Enter` to unarchive, `x` to delete)

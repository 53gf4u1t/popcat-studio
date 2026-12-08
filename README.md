<div align="center">

# Popcat Studio

**An open-source agent skill and CLI toolkit for producing animated 60fps YouTube Shorts from a single prompt.**

[![License: MIT](https://img.shields.io/badge/License-MIT-cba6f7.svg?style=flat-square)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-89b4fa.svg?style=flat-square)](pyproject.toml)
[![Remotion 4](https://img.shields.io/badge/Remotion-4.0-a6e3a1.svg?style=flat-square)](05_BuildScenes/package.json)
[![CI](https://github.com/53gf4u1t/popcat-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/53gf4u1t/popcat-studio/actions/workflows/ci.yml)

[Quick Install](#install-for-your-coding-agent) · [How It Works](#how-it-works) · [Export TUI](#export-tui--cli) · [Contributing](CONTRIBUTING.md)

</div>

---

Popcat Studio turns coding agents (Claude Code, Antigravity, Codex, Cursor, OpenCode, Freebuff) into a critic-gated 8-step video studio. Give it a theme like *"a money/finance vid"* and it researches a verified hook, writes a tight `60–85s` script, synthesizes narration with 60fps word alignment, builds and visually critiques every Remotion scene in parallel, encodes a `1080×1920 @ 60fps` MP4 with auto-ducked BGM, and packages pure-ASCII metadata for YouTube Studio.

<p align="center">
  <img src="docs/assets/tui-preview.svg" alt="Popcat Studio Catppuccin Mocha Export TUI" width="100%" />
</p>

## Why It's Built This Way

- **Critic-gated quality** — Every creative and visual stage pairs a builder subagent with an independent critic subagent plus strict JSON schema validation ([`validate_step_output.py`](validate_step_output.py)).
- **Parallel scene building + visual QA** — Each beat compiles into an isolated `SceneXX.tsx`, renders keyframe PNGs, gets inspected frame-by-frame, and passes a cross-scene continuity audit before master encoding.
- **Cross-platform voice & fonts** — Uses the exact same **Qwen3-TTS 1.7B CustomVoice (`ryan`)** narrator on every OS (`mlx-audio` + `mlx-whisper` on Apple Silicon; official `qwen-tts` on Linux/Windows CUDA or CPU + `faster-whisper`, with `--engine edge-tts` optional for tiny containers) and bundles `Plus Jakarta Sans` + `JetBrains Mono` via `@remotion/google-fonts` so headless Linux containers never render blank boxes.
- **Catppuccin Mocha Export TUI** — Browse finished episodes, inspect duration/ASCII health, and copy YouTube Studio titles, descriptions, chapters, and tags straight to your clipboard.

---

## How It Works

```mermaid
flowchart LR
    S1["01 Choose Topic\nProposer + Critic"] --> S2["02 Research\nFacts + Parable"]
    S2 --> S3["03 Storyboard\nPhonetic TTS + Cues"]
    S3 --> S4["04 Voice & Timing\nQwen3 / Edge + Whisper"]
    S4 --> S5["05 Build Scenes\nParallel Remotion + QA"]
    S5 --> S6["06 Visual QA\nCross-Scene Continuity"]
    S6 --> S7["07 Render Final\n1080x1920 @ 60fps MP4"]
    S7 --> S8["08 Export Package\nCatppuccin Mocha TUI"]
```

<details>
<summary><strong>Explore the 8 pipeline stages</strong></summary>

| Step | Folder | What It Does | Quality Gate |
|---|---|---|---|
| **01** | [`01_ChooseTopic/`](01_ChooseTopic/STEP.md) | Scans past episodes, seeds from live news, proposes & ranks 5 concepts | Topic Critic (`>= 75/100`) + schema |
| **02** | [`02_ResearchAndIdeation/`](02_ResearchAndIdeation/STEP.md) | Verifies primary facts and maps the mechanism to a simple Bob parable | Fact & Story Critic + schema |
| **03** | [`03_ScriptAndStoryboard/`](03_ScriptAndStoryboard/STEP.md) | Writes 100% phonetic `tts`, atomic caption `phrases`, and phrase-locked cues | Showrunner Critic + schema |
| **04** | [`04_VoiceAndTiming/`](04_VoiceAndTiming/STEP.md) | Synthesizes `-14 LUFS` narration and aligns 60fps word & lip-sync frames | `verify_timing.py` (`<= 170s`) |
| **05** | [`05_BuildScenes/`](05_BuildScenes/STEP.md) | Parallel builders craft `Scene00.tsx..SceneNN.tsx` + render keyframe PNGs | Per-Scene Visual Critic + `tsc` |
| **06** | [`06_VisualQA/`](06_VisualQA/STEP.md) | Renders full-episode start/mid/end stills across all scene cuts | Full-Episode Continuity Critic |
| **07** | [`07_RenderFinal/`](07_RenderFinal/STEP.md) | Encodes H.264/AAC MP4 with sidechain-ducked BGM + Popcat outro | `ffprobe` + `<= 170s` hard cap |
| **08** | [`08_UploadToYouTube/`](08_UploadToYouTube/STEP.md) | Builds pure-ASCII `08_youtube_upload.json` for manual YouTube upload | Schema check + Export TUI |

</details>

---

## Install for Your Coding Agent

**Prerequisites:** `python >= 3.11`, [`uv`](https://docs.astral.sh/uv/), [`bun`](https://bun.sh/), and `ffmpeg`.

```bash
# Quickest universal install (works across Claude Code, Codex, Cursor, Antigravity, OpenCode, etc.)
npx skills add 53gf4u1t/popcat-studio
```

<details>
<summary><strong>Manual git clone + setup (recommended if you want to fork or customize)</strong></summary>

```bash
git clone https://github.com/53gf4u1t/popcat-studio.git
cd popcat-studio

# 1. Install Remotion renderer dependencies
cd 05_BuildScenes && bun install && cd ..

# 2. Pre-sync Step 04 audio/alignment environment
cd 04_VoiceAndTiming && uv sync && cd ..

# 3. Verify the Catppuccin Mocha Export TUI
uv run popcat-export --list
```

</details>

<details>
<summary><strong>Claude Code</strong></summary>

```bash
git clone https://github.com/53gf4u1t/popcat-studio.git ~/.claude/skills/popcat-studio
```

Then invoke `/popcat-studio a space physics vid` inside any project folder.

</details>

<details>
<summary><strong>Antigravity / Gemini CLI</strong></summary>

```bash
git clone https://github.com/53gf4u1t/popcat-studio.git ~/.agents/skills/popcat-studio
```

Then invoke `/popcat-studio a money/finance vid`.

</details>

<details>
<summary><strong>OpenAI Codex CLI</strong></summary>

```bash
git clone https://github.com/53gf4u1t/popcat-studio.git ~/.codex/skills/popcat-studio
```

Ask Codex to run the `popcat-studio` skill for your topic.

</details>

<details>
<summary><strong>Cursor / Windsurf / OpenCode / Freebuff</strong></summary>

Clone or symlink this repo into your agent's skills directory (for example `.cursor/skills/popcat-studio` or `~/.agents/skills/popcat-studio`), or point your agent directly at [`SKILL.md`](SKILL.md).

On **headless Linux containers** without system fonts or root:
- `@remotion/google-fonts` loads `Plus Jakarta Sans` and `JetBrains Mono` automatically when online.
- Step 04 automatically switches from Apple Silicon `mlx-audio` to PyTorch `qwen-tts` (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`, same `ryan` voice on CUDA or CPU) + `faster-whisper` (pass `--engine edge-tts` if you want a zero-RAM cloud fallback).

</details>

---

## CLI & Export TUI (`popcat`)

Popcat Studio ships a unified **`popcat` CLI** designed for both humans (Rich tables + Catppuccin Mocha TUI) and AI coding agents (`--json` on every non-interactive subcommand):

```bash
# Inspect environment & episodes
uv run popcat doctor --json
uv run popcat list
uv run popcat show latest --field description
uv run popcat status latest --json

# Run pipeline stages & validation
uv run popcat topics --json
uv run popcat validate 03 ./Results/<video_id> --json
uv run popcat voice ./Results/<video_id>
uv run popcat preview ./Results/<video_id> --scene 0
uv run popcat preview ./Results/<video_id> --continuity
uv run popcat assemble ./Results/<video_id>
uv run popcat render ./Results/<video_id>
uv run popcat pack ./Results/<video_id>

# Copy metadata directly or launch the interactive Catppuccin Mocha TUI
uv run popcat copy latest description
uv run popcat export --results-dir ./Results   # alias: `uv run export`
```

*(When run as a coding-agent skill, the agent also prints the finished `final_video.mp4` path, Title, Description, and Tags directly in its final reply for instant copy-paste.)*

<details>
<summary><strong>TUI keyboard shortcuts & environment variables</strong></summary>

| Key | Action |
|---|---|
| `j` / `k` or `↑` / `↓` | Navigate episodes or scroll inspector |
| `Tab` | Switch focus between Episodes table and Inspector |
| `1`–`4` | Switch tabs (`Overview`, `Description`, `Tags & Chapters`, `Files & JSON`) |
| `Enter` | Copy active tab's primary field |
| `t` / `d` / `g` / `a` / `p` | Quick-copy Title, Description, Tags, Full Bundle, or MP4 path |
| `/` (`Esc` to clear) | Live-filter episodes by title or slug |
| `o` / `r` / `?` / `q` | Reveal in Finder/Explorer, Rebuild Step 08 JSON, Help, Quit |

**Optional environment variables** (override defaults without editing scripts):

```bash
export POPCAT_RESULTS_DIR="$HOME/Videos/Popcat/Results"
export POPCAT_CHANNEL_NAME="Your Channel Name"
export POPCAT_CHANNEL_HANDLE="@yourhandle"
```

</details>

<details>
<summary><strong>Voiceover & alignment backends by platform</strong></summary>

| Platform | Default TTS (`--engine auto`) | Default Word Alignment |
|---|---|---|
| **macOS Apple Silicon** | `mlx-audio` (`mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit`, `ryan`) | Local `mlx-community/whisper-base-mlx` |
| **Linux / Windows (CUDA or CPU)** | `qwen-tts` (`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`, `ryan`) | Local `faster-whisper` (`base.en`, CPU `int8`) |

Same `Qwen3-TTS 1.7B` (`ryan`) voice on every OS. Force a specific backend anytime with `--engine qwen3-mlx`, `--engine qwen3-torch`, or `--engine edge-tts` (lightweight zero-RAM cloud fallback).

</details>

---

## Contributing

Contributions, forks, and ideas are very welcome! Whether you want to add new Popcat accessories, custom BGM moods, new Remotion diagram primitives, Linux/Windows voice backends (Kokoro, Chatterbox, Piper), or TUI features, check out **[CONTRIBUTING.md](CONTRIBUTING.md)** for setup notes and good first issues.

## License

Released under the [MIT License](LICENSE). Use it as a skill, fork it, customize the mascot and branding, and ship your own channel.

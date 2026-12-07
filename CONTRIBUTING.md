# Contributing to Popcat Studio

Thanks for considering contributing to **Popcat Studio**! Forks, bug fixes, new visual primitives, cross-platform improvements, and new TTS/alignment backends are all welcome.

## Great Places to Contribute (Good First Issues)

- **Popcat Accessories & Props** (`05_BuildScenes/src/components/PopcatActor.tsx`, `StagePrimitives.tsx`): Add new vector accessories (e.g., chef hat, headphones, monocle) or reusable Neo-Brutalist skit props.
- **BGM Moods & Sound Design** (`05_BuildScenes/scripts/generate_channel_audio.py`): Add new procedural royalty-free background music moods alongside `playful_mischief`, `curious_wonder`, and `tense_unraveling`.
- **Cross-Platform TTS Backends** (`04_VoiceAndTiming/synthesize_voiceover.py`): Add optional local Linux/CUDA TTS engines (such as Kokoro, Chatterbox, or Piper) behind `--engine`.
- **Export TUI Enhancements** (`08_UploadToYouTube/export.py`): Add batch export, thumbnail ASCII preview, or YouTube Shorts checklist badges.
- **Agent Compatibility** (`SKILL.md`, `0N_*/STEP.md`): Refine skill ergonomics for Claude Code, Codex CLI, Cursor, OpenCode, Freebuff, and other agent harnesses.

## Local Development Setup

```bash
git clone https://github.com/53gf4u1t/popcat-studio.git
cd popcat-studio

# Install root CLI + TUI
uv sync

# Install Remotion renderer deps & verify TypeScript
cd 05_BuildScenes && bun install && bun run typecheck && cd ..
```

## Before Opening a Pull Request

Run the quick verification checks locally:

```bash
# 1. Python syntax check across all scripts
python3 -m py_compile validate_step_output.py \
  01_ChooseTopic/list_past_topics.py \
  04_VoiceAndTiming/synthesize_voiceover.py \
  04_VoiceAndTiming/verify_timing.py \
  05_BuildScenes/assemble_episode.py \
  05_BuildScenes/render_scene_frames.py \
  06_VisualQA/render_continuity_strip.py \
  07_RenderFinal/render_final.py \
  08_UploadToYouTube/upload_to_youtube.py \
  08_UploadToYouTube/export.py

# 2. Remotion TypeScript check
cd 05_BuildScenes && bun run typecheck && cd ..

# 3. CLI smoke test
uv run popcat-export --list
```

## PR Guidelines

- Keep paths **100% portable** — never commit hardcoded home directories (like `/Users/...` or `/home/...`).
- Keep `SKILL.md` and `0N_*/STEP.md` synced when changing CLI flags or JSON schemas.
- Preserve canonical JSON schemas enforced by [`validate_step_output.py`](validate_step_output.py) rather than adding silent key-alias fallbacks.
- Keep PRs focused and concise with a short description of what changed and how you tested it.

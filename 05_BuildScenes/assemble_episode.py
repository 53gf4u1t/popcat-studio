import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

STEP_DIR = Path(__file__).resolve().parent
ACTIVE_DIR = STEP_DIR / "src" / "active_episode"
PUBLIC_DIR = STEP_DIR / "public"
BGM_DIR = PUBLIC_DIR / "bgm"

VALID_BGM_MOODS = ("playful_mischief", "curious_wonder", "tense_unraveling")


def rewrite_scene_imports(tsx_code: str) -> str:
    code = re.sub(r'from\s+["\']@framework["\']', 'from "../index"', tsx_code)
    code = re.sub(r'from\s+["\']@framework/([^"\']+)["\']', r'from "../\1"', code)
    return code


def infer_bgm_mood_from_metadata(episode_dir: Path) -> str:
    """Resolve `bgmMood` from 03_storyboard.json -> 01_topic.json -> universal emotional keyword fallback."""
    text_chunks: list[str] = [episode_dir.name]

    for fname in ("03_storyboard.json", "01_topic.json"):
        fpath = episode_dir / fname
        if not fpath.exists():
            continue
        try:
            data = json.loads(fpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        raw_mood = str(data.get("bgmMood") or "").strip().lower()
        if raw_mood in ("none", "off", "silent"):
            return "none"
        if raw_mood in VALID_BGM_MOODS:
            return raw_mood
        for key in ("title", "topic", "category", "hook", "summary", "logline", "angle"):
            val = data.get(key)
            if isinstance(val, str):
                text_chunks.append(val)

    blob = " ".join(text_chunks).lower()
    tense_keywords = (
        "crash", "collapse", "crisis", "disaster", "spiral", "panic",
        "meltdown", "doom", "backfire", "catastrophe", "contagion",
        "implode", "bankrupt", "chain reaction", "unravel", "trapped",
    )
    wonder_keywords = (
        "physics", "quantum", "brain", "biology", "evolution", "space",
        "planet", "ocean", "paradox", "illusion", "optics", "chemistry",
        "science", "nature", "invention", "anatomy", "memory", "perception",
        "universe", "gravity", "astronomy",
    )
    if any(k in blob for k in tense_keywords):
        return "tense_unraveling"
    if any(k in blob for k in wonder_keywords):
        return "curious_wonder"
    return "playful_mischief"


def resolve_bgm_public_path(episode_dir: Path, cli_bgm_mood: str | None) -> tuple[str | None, str]:
    """Return `(public_rel_path_or_None, resolved_mood_label)`."""
    mood = (cli_bgm_mood or "").strip().lower() or infer_bgm_mood_from_metadata(episode_dir)
    if mood in ("none", "off", "silent"):
        return None, "none"

    candidates = [mood]
    if mood not in VALID_BGM_MOODS:
        candidates.append("playful_mischief")

    for stem in candidates:
        for ext in (".wav", ".mp3", ".m4a", ".ogg"):
            candidate_path = BGM_DIR / f"{stem}{ext}"
            if candidate_path.exists():
                return f"bgm/{stem}{ext}", stem

    return None, "missing"


def main():
    parser = argparse.ArgumentParser(
        description="Assemble all approved SceneXX.tsx files into a unified EpisodeVideo composition and verify TypeScript compilation."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id> containing 04_timing.json, voiceover.wav, and scenes/SceneXX.tsx.",
    )
    parser.add_argument(
        "--skip-critic-check",
        action="store_true",
        help="Allow assembly even if some scenes are missing critic_review.json with verdict=APPROVED.",
    )
    parser.add_argument(
        "--include-outro",
        action="store_true",
        help="Append the templated Like & Subscribe outro card at the end of EpisodeVideo (used automatically by Step 07).",
    )
    parser.add_argument(
        "--outro-frames",
        type=int,
        default=150,
        help="Duration of the Like & Subscribe outro in frames @ 60fps (default: 150 = 2.5s).",
    )
    parser.add_argument(
        "--bgm-mood",
        type=str,
        default=None,
        help="Optional channel BGM mood override ('playful_mischief', 'curious_wonder', 'tense_unraveling', a custom stem in public/bgm/, or 'none'). Defaults to 03_storyboard.json / 01_topic.json bgmMood.",
    )
    parser.add_argument(
        "--seamless-loop",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable seamless end-to-start loop audio/BGM handling in ShortVideo (auto-enabled when 04_timing.json sets seamlessLoop=true and no outro is appended).",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    timing_path = episode_dir / "04_timing.json"
    wav_path = episode_dir / "voiceover.wav"
    scenes_dir = episode_dir / "scenes"

    if not timing_path.exists():
        print(f"ERROR: Missing {timing_path}", file=sys.stderr)
        sys.exit(1)
    if not wav_path.exists():
        print(f"ERROR: Missing {wav_path}", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(timing_path.read_text(encoding="utf-8"))
    beats = manifest.get("beats", [])
    total_frames = int(manifest.get("totalFrames", 60))
    fps = int(manifest.get("fps", 60))

    missing_scenes: list[str] = []
    unapproved_scenes: list[str] = []

    for i, beat in enumerate(beats):
        scene_name = f"Scene{i:02d}"
        scene_file = scenes_dir / f"{scene_name}.tsx"
        if not scene_file.exists():
            missing_scenes.append(f"{scene_name}.tsx ({beat['id']})")
            continue

        critic_file = episode_dir / "qa" / f"scene_{i:02d}" / "critic_review.json"
        if not args.skip_critic_check:
            if not critic_file.exists():
                unapproved_scenes.append(f"{scene_name}: missing {critic_file}")
            else:
                review = json.loads(critic_file.read_text(encoding="utf-8"))
                if review.get("verdict") != "APPROVED":
                    unapproved_scenes.append(
                        f"{scene_name}: verdict={review.get('verdict')} (must be APPROVED)"
                    )

    if missing_scenes:
        print("ERROR: Missing scene files:\n  - " + "\n  - ".join(missing_scenes), file=sys.stderr)
        sys.exit(1)

    if unapproved_scenes:
        print(
            "ERROR: Unapproved scenes (every scene must pass its Per-Scene Critic before assembly):\n  - "
            + "\n  - ".join(unapproved_scenes),
            file=sys.stderr,
        )
        sys.exit(1)

    # Prepare active_episode directory
    if ACTIVE_DIR.exists():
        shutil.rmtree(ACTIVE_DIR)
    ACTIVE_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    # Copy voiceover.wav into public/voiceover.wav
    shutil.copy2(wav_path, PUBLIC_DIR / "voiceover.wav")
    shutil.copy2(timing_path, ACTIVE_DIR / "04_timing.json")

    import_lines: list[str] = []
    switch_lines: list[str] = []

    for i in range(len(beats)):
        scene_name = f"Scene{i:02d}"
        src_tsx = (scenes_dir / f"{scene_name}.tsx").read_text(encoding="utf-8")
        (ACTIVE_DIR / f"{scene_name}.tsx").write_text(
            rewrite_scene_imports(src_tsx), encoding="utf-8"
        )
        import_lines.append(f'import * as Mod{i:02d} from "./{scene_name}";')
        switch_lines.append(
            f"    case {i}: {{\n"
            f"      const Comp = (Mod{i:02d} as any).{scene_name} || (Mod{i:02d} as any).default;\n"
            f"      return <Comp {{...props}} />;\n"
            f"    }}"
        )

    barrel_code = (
        'import React from "react";\n'
        'import { BeatSceneRenderProps } from "@framework";\n'
        + "\n".join(import_lines)
        + "\n\nexport const renderEpisodeBeat = (props: BeatSceneRenderProps): React.ReactNode => {\n"
        + "  switch (props.beat.index) {\n"
        + "\n".join(switch_lines)
        + "\n    default:\n      return null;\n  }\n};\n"
    )
    (scenes_dir / "index.tsx").write_text(barrel_code, encoding="utf-8")
    (ACTIVE_DIR / "index.tsx").write_text(
        rewrite_scene_imports(barrel_code), encoding="utf-8"
    )

    outro_frames = max(0, int(args.outro_frames)) if args.include_outro else 0
    composition_frames = total_frames + outro_frames
    include_outro_js = "true" if outro_frames > 0 else "false"
    if outro_frames > 0:
        seamless_loop = False
    elif args.seamless_loop is not None:
        seamless_loop = bool(args.seamless_loop)
    else:
        seamless_loop = bool(manifest.get("seamlessLoop", False))
    seamless_loop_js = "true" if seamless_loop else "false"
    bgm_rel_path, bgm_label = resolve_bgm_public_path(episode_dir, args.bgm_mood)
    bgm_prop_js = json.dumps(bgm_rel_path) if bgm_rel_path else "null"

    entry_code = f"""import React from "react";
import {{ Composition, registerRoot }} from "remotion";
import {{ ShortVideo, BeatTimingData }} from "../ShortVideo";
import timingData from "./04_timing.json";
import {{ renderEpisodeBeat }} from "./index";

const beats = (timingData as any).beats as BeatTimingData[];

export const EpisodeVideo: React.FC = () => {{
  return (
    <ShortVideo
      beats={{beats}}
      audioFile="voiceover.wav"
      bgmFile={{{bgm_prop_js}}}
      seamlessLoop={{{seamless_loop_js}}}
      renderBeat={{renderEpisodeBeat}}
      includeOutro={{{include_outro_js}}}
      outroDurationFrames={{{outro_frames}}}
    />
  );
}};

export const RemotionRoot: React.FC = () => {{
  return (
    <Composition
      id="EpisodeVideo"
      component={{EpisodeVideo}}
      durationInFrames={{{composition_frames}}}
      fps={{{fps}}}
      width={{1080}}
      height={{1920}}
    />
  );
}};

registerRoot(RemotionRoot);
"""
    (ACTIVE_DIR / "entry_episode.tsx").write_text(entry_code, encoding="utf-8")

    tsc_res = subprocess.run(
        ["bun", "x", "tsc", "--noEmit"],
        cwd=str(STEP_DIR),
        capture_output=True,
        text=True,
    )
    if tsc_res.returncode != 0:
        print(f"TYPESCRIPT ERROR during episode assembly:\n{tsc_res.stdout}\n{tsc_res.stderr}", file=sys.stderr)
        sys.exit(1)

    mode_label = "seamless-loop" if seamless_loop else (f"outro={outro_frames}f" if outro_frames > 0 else "standard")
    print(
        f"ASSEMBLED {len(beats)} scenes ({total_frames} story frames + {outro_frames} outro frames = {composition_frames} frames @ {fps}fps, bgm={bgm_label}, mode={mode_label}) -> src/active_episode/entry_episode.tsx (TSC PASS)"
    )


if __name__ == "__main__":
    main()

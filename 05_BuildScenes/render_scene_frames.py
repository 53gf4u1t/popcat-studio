import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

STEP_DIR = Path(__file__).resolve().parent
BRIDGE_DIR = STEP_DIR / "src" / "scenes_bridge"
OLD_LOCK_FILE = STEP_DIR / ".render_scene.lock"


def select_keyframes_for_beat(beat: dict) -> list[tuple[int, str]]:
    dur = max(1, int(beat.get("durationInFrames", beat["endFrame"] - beat["startFrame"])))
    timeline = beat.get("stageTimeline", [])
    keyframes: list[tuple[int, str]] = []

    if timeline:
        for cue in timeline:
            c_idx = int(cue.get("cueIndex", 0))
            l_start = max(0, int(cue.get("localStartFrame", 0)))
            l_end = min(dur - 1, max(l_start, int(cue.get("localEndFrame", dur)) - 1))
            c_dur = max(1, l_end - l_start + 1)

            f_enter = min(l_end, l_start + min(10, c_dur // 4))
            f_mid = min(l_end, l_start + c_dur // 2)
            f_end = max(l_start, l_end - min(6, c_dur // 5))

            keyframes.append((f_enter, f"cue{c_idx}_start"))
            if abs(f_mid - f_enter) >= 6:
                keyframes.append((f_mid, f"cue{c_idx}_mid"))
            if abs(f_end - f_mid) >= 6:
                keyframes.append((f_end, f"cue{c_idx}_end"))
    else:
        for frac, tag in [(0.08, "start"), (0.35, "early_mid"), (0.65, "late_mid"), (0.92, "end")]:
            f = min(dur - 1, max(0, int(round(dur * frac))))
            keyframes.append((f, tag))

    # Deduplicate frames within 3 frames of each other
    deduped: list[tuple[int, str]] = []
    for frame, tag in sorted(keyframes, key=lambda x: x[0]):
        if not deduped or abs(frame - deduped[-1][0]) >= 4:
            deduped.append((frame, tag))
    return deduped


def shift_beat_to_zero(beat: dict) -> dict:
    b = copy.deepcopy(beat)
    offset = int(b["startFrame"])
    dur = max(1, int(b.get("durationInFrames", b["endFrame"] - b["startFrame"])))
    b["startFrame"] = 0
    b["endFrame"] = dur
    b["durationInFrames"] = dur

    for p in b.get("phrases", []):
        p["startFrame"] = max(0, int(p["startFrame"]) - offset)
        p["endFrame"] = min(dur, max(p["startFrame"] + 1, int(p["endFrame"]) - offset))
        for w in p.get("words", []):
            w["startFrame"] = max(0, int(w["startFrame"]) - offset)
            w["endFrame"] = min(dur, max(w["startFrame"] + 1, int(w["endFrame"]) - offset))

    for w in b.get("words", []):
        w["startFrame"] = max(0, int(w["startFrame"]) - offset)
        w["endFrame"] = min(dur, max(w["startFrame"] + 1, int(w["endFrame"]) - offset))

    return b


def rewrite_scene_imports(tsx_code: str) -> str:
    code = re.sub(r'from\s+["\']@framework["\']', 'from "../index"', tsx_code)
    code = re.sub(r'from\s+["\']@framework/([^"\']+)["\']', r'from "../\1"', code)
    return code


def main():
    parser = argparse.ArgumentParser(
        description="Render isolated QA keyframe PNGs for a single SceneXX.tsx in a single Remotion pass."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id> containing 04_timing.json and scenes/SceneXX.tsx.",
    )
    parser.add_argument(
        "--scene-index",
        type=int,
        required=True,
        help="Zero-based scene/beat index (e.g. 0 for Scene00.tsx).",
    )
    parser.add_argument(
        "--extra-frames",
        default=None,
        help="Optional comma-separated local frame numbers to render in addition to automatic cue keyframes.",
    )
    parser.add_argument(
        "--keep-bridge",
        action="store_true",
        help="Keep temporary bridge files in src/scenes_bridge/ after rendering.",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    idx = args.scene_index
    scene_name = f"Scene{idx:02d}"
    scene_path = episode_dir / "scenes" / f"{scene_name}.tsx"
    timing_path = episode_dir / "04_timing.json"

    if not timing_path.exists():
        print(f"ERROR: Missing {timing_path}", file=sys.stderr)
        sys.exit(1)
    if not scene_path.exists():
        print(f"ERROR: Missing {scene_path}", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(timing_path.read_text(encoding="utf-8"))
    beats = manifest.get("beats", [])
    if idx < 0 or idx >= len(beats):
        print(f"ERROR: scene-index {idx} out of range (0..{len(beats) - 1})", file=sys.stderr)
        sys.exit(1)

    beat = beats[idx]
    local_beat = shift_beat_to_zero(beat)
    dur_frames = int(local_beat["durationInFrames"])

    # Select keyframes before writing entry file so we can render all keyframes in ONE Remotion pass
    keyframes = select_keyframes_for_beat(beat)
    if args.extra_frames:
        for raw_f in args.extra_frames.split(","):
            raw_f = raw_f.strip()
            if raw_f.isdigit():
                f_val = min(dur_frames - 1, max(0, int(raw_f)))
                keyframes.append((f_val, "custom"))
        keyframes = sorted(set(keyframes), key=lambda x: x[0])

    frame_numbers = [f for f, _ in keyframes]

    OLD_LOCK_FILE.unlink(missing_ok=True)
    BRIDGE_DIR.mkdir(parents=True, exist_ok=True)
    bridge_scene_path = BRIDGE_DIR / f"{scene_name}.tsx"
    bridge_entry_path = BRIDGE_DIR / f"entry_{scene_name}.tsx"
    bridge_beat_json = BRIDGE_DIR / f"beat_{idx:02d}.json"
    bridge_tsconfig_path = BRIDGE_DIR / f"tsconfig.{scene_name}.json"

    raw_tsx = scene_path.read_text(encoding="utf-8")
    bridge_scene_path.write_text(rewrite_scene_imports(raw_tsx), encoding="utf-8")
    bridge_beat_json.write_text(json.dumps(local_beat, indent=2), encoding="utf-8")

    isolated_tsconfig = {
        "extends": "../../tsconfig.json",
        "include": [
            "../env.d.ts",
            "../theme.ts",
            "../choreography.ts",
            "../ShortVideo.tsx",
            "../index.tsx",
            "../components/**/*",
            f"{scene_name}.tsx",
            f"entry_{scene_name}.tsx",
            f"beat_{idx:02d}.json",
        ],
    }
    bridge_tsconfig_path.write_text(json.dumps(isolated_tsconfig, indent=2), encoding="utf-8")

    entry_code = f"""import React from "react";
import {{ Composition, Sequence, registerRoot, useCurrentFrame }} from "remotion";
import {{ ShortVideo, BeatTimingData }} from "../ShortVideo";
import * as SceneMod from "./{scene_name}";
import beatData from "./beat_{idx:02d}.json";

const SceneComp = (SceneMod as any).{scene_name} || (SceneMod as any).default;
const beat = beatData as unknown as BeatTimingData;
const KEYFRAMES: number[] = {json.dumps(frame_numbers)};

const IsolatedSceneWrapper: React.FC = () => {{
  return (
    <ShortVideo
      beats={{[beat]}}
      audioFile=""
      renderBeat={{(props) => <SceneComp {{...props}} />}}
    />
  );
}};

const KeyframeSampler: React.FC = () => {{
  const sampleIdx = useCurrentFrame();
  const targetFrame = KEYFRAMES[Math.min(Math.max(0, sampleIdx), KEYFRAMES.length - 1)] ?? 0;
  return (
    <Sequence from={{sampleIdx - targetFrame}} durationInFrames={{{dur_frames}}}>
      <IsolatedSceneWrapper />
    </Sequence>
  );
}};

export const RemotionRoot: React.FC = () => {{
  return (
    <Composition
      id="ScenePreview"
      component={{KeyframeSampler}}
      durationInFrames={{{max(1, len(frame_numbers))}}}
      fps={{60}}
      width={{1080}}
      height={{1920}}
    />
  );
}};

registerRoot(RemotionRoot);
"""
    bridge_entry_path.write_text(entry_code, encoding="utf-8")

    qa_dir = episode_dir / "qa" / f"scene_{idx:02d}"
    tmp_seq_dir = qa_dir / "_tmp_seq"

    try:
        # 1. Isolated per-scene typecheck (does not collide with other concurrent scenes in scenes_bridge/)
        tsc_res = subprocess.run(
            ["bun", "x", "tsc", "--noEmit", "-p", str(bridge_tsconfig_path)],
            cwd=str(STEP_DIR),
            capture_output=True,
            text=True,
        )
        if tsc_res.returncode != 0:
            print(f"TYPESCRIPT ERROR in {scene_name}.tsx:\n{tsc_res.stdout}\n{tsc_res.stderr}", file=sys.stderr)
            sys.exit(1)

        # 2. Render all keyframes in ONE single Remotion sequence invocation
        qa_dir.mkdir(parents=True, exist_ok=True)
        for old_png in qa_dir.glob("frame_*.png"):
            old_png.unlink(missing_ok=True)
        shutil.rmtree(tmp_seq_dir, ignore_errors=True)

        rel_entry = f"src/scenes_bridge/entry_{scene_name}.tsx"
        cmd = [
            "bun",
            "x",
            "remotion",
            "render",
            rel_entry,
            "ScenePreview",
            str(tmp_seq_dir),
            "--sequence",
            "--image-format=png",
            "--quiet",
        ]
        res = subprocess.run(cmd, cwd=str(STEP_DIR), capture_output=True, text=True)
        if res.returncode != 0:
            print(
                f"REMOTION RENDER ERROR on {scene_name}:\n{res.stdout}\n{res.stderr}",
                file=sys.stderr,
            )
            sys.exit(1)

        seq_pngs = sorted(
            tmp_seq_dir.rglob("*.png"),
            key=lambda p: [int(tok) if tok.isdigit() else tok for tok in re.split(r"(\d+)", p.name)],
        )
        if len(seq_pngs) != len(keyframes):
            print(
                f"ERROR: Expected {len(keyframes)} PNGs from sequence render, found {len(seq_pngs)}.",
                file=sys.stderr,
            )
            sys.exit(1)

        rendered_files: list[str] = []
        for (frame_num, tag), src_png in zip(keyframes, seq_pngs):
            out_png = qa_dir / f"frame_{frame_num:04d}_{tag}.png"
            shutil.move(str(src_png), str(out_png))
            rendered_files.append(str(out_png))

        shutil.rmtree(tmp_seq_dir, ignore_errors=True)

        manifest_out = {
            "sceneIndex": idx,
            "sceneName": scene_name,
            "beatId": beat["id"],
            "durationInFrames": dur_frames,
            "renderedFrames": [
                {"localFrame": f, "tag": t, "path": p}
                for (f, t), p in zip(keyframes, rendered_files)
            ],
        }
        (qa_dir / "rendered_frames.json").write_text(json.dumps(manifest_out, indent=2), encoding="utf-8")
        print(
            f"RENDERED {len(rendered_files)} keyframes for {scene_name} ({beat['id']}) -> {qa_dir}"
        )
        for item in manifest_out["renderedFrames"]:
            print(f"  frame {item['localFrame']:4d} ({item['tag']}): {item['path']}")

    finally:
        shutil.rmtree(tmp_seq_dir, ignore_errors=True)
        if not args.keep_bridge:
            bridge_scene_path.unlink(missing_ok=True)
            bridge_entry_path.unlink(missing_ok=True)
            bridge_beat_json.unlink(missing_ok=True)
            bridge_tsconfig_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

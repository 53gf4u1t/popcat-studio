import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

STEP_DIR = Path(__file__).resolve().parent
BUILD_SCENES_DIR = STEP_DIR.parent / "05_BuildScenes"


def main():
    parser = argparse.ArgumentParser(
        description="Step 06: Render boundary and midpoint keyframes across the assembled EpisodeVideo in a single Remotion pass."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id> containing 04_timing.json and assembled scenes.",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    timing_path = episode_dir / "04_timing.json"
    if not timing_path.exists():
        print(f"ERROR: Missing {timing_path}", file=sys.stderr)
        sys.exit(1)

    # Ensure active_episode is assembled and up to date
    assemble_script = BUILD_SCENES_DIR / "assemble_episode.py"
    res_asm = subprocess.run(
        [sys.executable, str(assemble_script), "--episode-dir", str(episode_dir)],
        capture_output=True,
        text=True,
    )
    if res_asm.returncode != 0:
        print(f"ERROR assembling episode before continuity strip:\n{res_asm.stdout}\n{res_asm.stderr}", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(timing_path.read_text(encoding="utf-8"))
    beats = manifest.get("beats", [])
    total_frames = int(manifest.get("totalFrames", 60))

    out_dir = episode_dir / "qa" / "episode_continuity"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old_png in out_dir.glob("*.png"):
        old_png.unlink(missing_ok=True)

    # Collect all (scene_idx, beat, tag, global_frame, out_png) targets first
    sample_plan: list[tuple[int, dict, str, int, Path]] = []
    for i, beat in enumerate(beats):
        s_frame = int(beat["startFrame"])
        e_frame = int(beat["endFrame"])
        dur = max(1, e_frame - s_frame)

        f_start = min(total_frames - 1, s_frame + min(10, dur // 5))
        f_mid = min(total_frames - 1, s_frame + dur // 2)
        f_end = min(total_frames - 1, max(s_frame, e_frame - min(8, dur // 5)))

        for tag, g_frame in [("start", f_start), ("mid", f_mid), ("end", f_end)]:
            out_png = out_dir / f"scene_{i:02d}_{beat['id']}_{tag}_f{g_frame:05d}.png"
            sample_plan.append((i, beat, tag, g_frame, out_png))

    target_frames = [g_frame for _, _, _, g_frame, _ in sample_plan]

    active_dir = BUILD_SCENES_DIR / "src" / "active_episode"
    continuity_entry = active_dir / "entry_continuity.tsx"
    tmp_seq_dir = out_dir / "_tmp_seq"

    entry_code = f"""import React from "react";
import {{ Composition, Sequence, registerRoot, useCurrentFrame }} from "remotion";
import {{ ShortVideo, BeatTimingData }} from "../ShortVideo";
import timingData from "./04_timing.json";
import {{ renderEpisodeBeat }} from "./index";

const beats = (timingData as any).beats as BeatTimingData[];
const TARGET_FRAMES: number[] = {json.dumps(target_frames)};

const EpisodeStageOnly: React.FC = () => {{
  return (
    <ShortVideo
      beats={{beats}}
      audioFile=""
      renderBeat={{renderEpisodeBeat}}
    />
  );
}};

const ContinuitySampler: React.FC = () => {{
  const sampleIdx = useCurrentFrame();
  const targetFrame = TARGET_FRAMES[Math.min(Math.max(0, sampleIdx), TARGET_FRAMES.length - 1)] ?? 0;
  return (
    <Sequence from={{sampleIdx - targetFrame}} durationInFrames={{{total_frames}}}>
      <EpisodeStageOnly />
    </Sequence>
  );
}};

export const RemotionRoot: React.FC = () => {{
  return (
    <Composition
      id="ContinuityStrip"
      component={{ContinuitySampler}}
      durationInFrames={{{max(1, len(target_frames))}}}
      fps={{60}}
      width={{1080}}
      height={{1920}}
    />
  );
}};

registerRoot(RemotionRoot);
"""
    continuity_entry.write_text(entry_code, encoding="utf-8")

    try:
        shutil.rmtree(tmp_seq_dir, ignore_errors=True)
        cmd = [
            "bun",
            "x",
            "remotion",
            "render",
            "src/active_episode/entry_continuity.tsx",
            "ContinuityStrip",
            str(tmp_seq_dir),
            "--sequence",
            "--image-format=png",
            "--quiet",
        ]
        r = subprocess.run(cmd, cwd=str(BUILD_SCENES_DIR), capture_output=True, text=True)
        if r.returncode != 0:
            print(
                f"REMOTION ERROR rendering continuity strip:\n{r.stdout}\n{r.stderr}",
                file=sys.stderr,
            )
            sys.exit(1)

        seq_pngs = sorted(
            tmp_seq_dir.rglob("*.png"),
            key=lambda p: [int(tok) if tok.isdigit() else tok for tok in re.split(r"(\d+)", p.name)],
        )
        if len(seq_pngs) != len(sample_plan):
            print(
                f"ERROR: Expected {len(sample_plan)} continuity PNGs, found {len(seq_pngs)}.",
                file=sys.stderr,
            )
            sys.exit(1)

        per_scene_frames: dict[int, dict] = {}
        for (i, beat, tag, g_frame, out_png), src_png in zip(sample_plan, seq_pngs):
            shutil.move(str(src_png), str(out_png))
            per_scene_frames.setdefault(i, {})[tag] = {"globalFrame": g_frame, "path": str(out_png)}

        scene_Entries: list[dict] = []
        for i, beat in enumerate(beats):
            scene_Entries.append(
                {
                    "sceneIndex": i,
                    "beatId": beat["id"],
                    "phase": beat.get("phase", ""),
                    "headerTitle": beat.get("headerTitle", ""),
                    "startFrame": int(beat["startFrame"]),
                    "endFrame": int(beat["endFrame"]),
                    "frames": per_scene_frames[i],
                }
            )

        transitions: list[dict] = []
        for i in range(len(scene_Entries) - 1):
            curr_s = scene_Entries[i]
            next_s = scene_Entries[i + 1]
            transitions.append(
                {
                    "fromSceneIndex": i,
                    "toSceneIndex": i + 1,
                    "isLoopTransition": False,
                    "fromEndPng": curr_s["frames"]["end"]["path"],
                    "toStartPng": next_s["frames"]["start"]["path"],
                }
            )
        if len(scene_Entries) >= 2:
            last_s = scene_Entries[-1]
            first_s = scene_Entries[0]
            transitions.append(
                {
                    "fromSceneIndex": len(scene_Entries) - 1,
                    "toSceneIndex": 0,
                    "isLoopTransition": True,
                    "fromEndPng": last_s["frames"]["end"]["path"],
                    "toStartPng": first_s["frames"]["start"]["path"],
                }
            )

        continuity_manifest = {
            "videoId": manifest.get("videoId", episode_dir.name),
            "seamlessLoop": bool(manifest.get("seamlessLoop", False)),
            "loopBridge": manifest.get("loopBridge"),
            "totalScenes": len(scene_Entries),
            "totalFrames": total_frames,
            "scenes": scene_Entries,
            "boundaryTransitions": transitions,
        }

        manifest_file = out_dir / "continuity_manifest.json"
        manifest_file.write_text(json.dumps(continuity_manifest, indent=2), encoding="utf-8")
        print(
            f"RENDERED {len(scene_Entries) * 3} continuity keyframes across {len(scene_Entries)} scenes -> {out_dir}"
        )
    finally:
        shutil.rmtree(tmp_seq_dir, ignore_errors=True)
        continuity_entry.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

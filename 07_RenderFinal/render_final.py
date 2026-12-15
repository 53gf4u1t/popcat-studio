import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

STEP_DIR = Path(__file__).resolve().parent
BUILD_SCENES_DIR = STEP_DIR.parent / "05_BuildScenes"
MAX_SHORTS_DURATION_SEC = 170.0  # Strict 2m 50s cap (10s buffer under 3m 00s YouTube Shorts limit)
DEFAULT_OUTRO_SEC = 2.5  # Automatic silent Like & Subscribe outro card duration (150 frames @ 60fps)


def invalidate_step06_for_duration_violation(
    qa_review_path: Path, actual_dur: float, max_dur: float
) -> None:
    """Force the pipeline back through Step 05 and Step 06 when duration > 2m 50s (170.0s)."""
    payload = {}
    if qa_review_path.exists():
        try:
            payload = json.loads(qa_review_path.read_text(encoding="utf-8"))
        except Exception:
            payload = {}
    payload["verdict"] = "NEEDS_REASSESSMENT_AFTER_DURATION_TRIM"
    payload["durationViolation"] = {
        "actualDurationSec": actual_dur,
        "maxAllowedDurationSec": max_dur,
        "requiredWorkflow": (
            "Video exceeds 2m 50s (170.0s) YouTube Shorts safety cap. "
            "Return to Step 05 (and Step 03/04 if audio needs trimming) to tighten the scenes, "
            "and THEN MUST proceed back through Step 06 (06_VisualQA) to reassess continuity "
            "before running Step 07 again. Do NOT skip Step 06."
        ),
    }
    qa_review_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def format_timestamp(seconds: float) -> str:
    total_sec = max(0, int(round(seconds)))
    mins = total_sec // 60
    secs = total_sec % 60
    return f"{mins:02d}:{secs:02d}"


def probe_mp4(mp4_path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,bit_rate:stream=index,codec_name,codec_type,width,height,r_frame_rate,sample_rate,channels",
        "-of",
        "json",
        str(mp4_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def cleanup_framework_temp():
    active_dir = BUILD_SCENES_DIR / "src" / "active_episode"
    bridge_dir = BUILD_SCENES_DIR / "src" / "scenes_bridge"
    temp_wav = BUILD_SCENES_DIR / "public" / "voiceover.wav"

    if active_dir.exists():
        shutil.rmtree(active_dir, ignore_errors=True)
    if bridge_dir.exists():
        shutil.rmtree(bridge_dir, ignore_errors=True)
    temp_wav.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Step 07: Render final 1080x1920 60fps MP4, verify streams via ffprobe, generate release info, and clean Framework temp files."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id>.",
    )
    parser.add_argument(
        "--thumbnail-frame",
        type=int,
        default=None,
        help="Optional global frame number for thumbnail.png (defaults to midpoint of beat 0).",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=18,
        help="H.264 CRF quality (default 18 for crisp vector graphics).",
    )
    parser.add_argument(
        "--skip-qa-check",
        action="store_true",
        help="Allow rendering even if 06_continuity_review.json is not APPROVED.",
    )
    parser.add_argument(
        "--keep-mounted",
        action="store_true",
        help="Keep src/active_episode/ and public/voiceover.wav mounted after rendering.",
    )
    parser.add_argument(
        "--max-duration-sec",
        type=float,
        default=MAX_SHORTS_DURATION_SEC,
        help="Hard maximum video duration in seconds including silent outro (default 170.0s = 2m 50s for YouTube Shorts).",
    )
    parser.add_argument(
        "--outro-sec",
        type=float,
        default=None,
        help="Optional duration in seconds for the Like & Subscribe outro card (defaults to 0.0s in seamless-loop mode, or 2.5s for legacy non-loop episodes).",
    )
    parser.add_argument(
        "--seamless-loop",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Render as a seamless end-to-start loop with no outro card (auto-enabled when 04_timing.json sets seamlessLoop=true unless --outro-sec > 0).",
    )
    parser.add_argument(
        "--bgm-mood",
        type=str,
        default=None,
        help="Optional channel BGM mood override ('playful_mischief', 'curious_wonder', 'tense_unraveling', custom stem, or 'none').",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    timing_path = episode_dir / "04_timing.json"
    qa_review_path = episode_dir / "06_continuity_review.json"

    if not timing_path.exists():
        print(f"ERROR: Missing {timing_path}", file=sys.stderr)
        sys.exit(1)

    if not args.skip_qa_check:
        if not qa_review_path.exists():
            print(
                f"ERROR: Missing {qa_review_path}. Complete Step 06 (06_VisualQA) before final render.",
                file=sys.stderr,
            )
            sys.exit(1)
        qa_data = json.loads(qa_review_path.read_text(encoding="utf-8"))
        if qa_data.get("verdict") != "APPROVED":
            print(
                f"ERROR: 06_continuity_review.json verdict is '{qa_data.get('verdict')}' (must be 'APPROVED').",
                file=sys.stderr,
            )
            sys.exit(1)

    manifest = json.loads(timing_path.read_text(encoding="utf-8"))
    beats = manifest.get("beats", [])
    fps = int(manifest.get("fps", 60))
    story_dur = float(manifest.get("totalDurationSec", 0.0))
    story_frames = int(manifest.get("totalFrames", 60))
    manifest_loop = bool(manifest.get("seamlessLoop", False))

    if args.outro_sec is not None:
        outro_sec = max(0.0, float(args.outro_sec))
        is_seamless_loop = (outro_sec == 0.0) and (
            bool(args.seamless_loop) if args.seamless_loop is not None else manifest_loop
        )
    elif args.seamless_loop is True:
        outro_sec = 0.0
        is_seamless_loop = True
    elif args.seamless_loop is False:
        outro_sec = DEFAULT_OUTRO_SEC
        is_seamless_loop = False
    else:
        is_seamless_loop = manifest_loop
        outro_sec = 0.0 if is_seamless_loop else DEFAULT_OUTRO_SEC

    outro_frames = max(0, int(round(outro_sec * fps)))
    outro_dur = round(outro_frames / fps, 3)
    expected_dur = round(story_dur + outro_dur, 3)
    total_frames = story_frames + outro_frames

    # Assemble & typecheck episode into 05_BuildScenes/src/active_episode/
    assemble_script = BUILD_SCENES_DIR / "assemble_episode.py"
    asm_cmd = [
        sys.executable,
        str(assemble_script),
        "--episode-dir",
        str(episode_dir),
    ]
    if outro_frames > 0:
        asm_cmd.extend(["--include-outro", "--outro-frames", str(outro_frames)])
    elif is_seamless_loop:
        asm_cmd.append("--seamless-loop")
    else:
        asm_cmd.append("--no-seamless-loop")
    if args.bgm_mood:
        asm_cmd.extend(["--bgm-mood", str(args.bgm_mood)])
    res_asm = subprocess.run(
        asm_cmd,
        capture_output=True,
        text=True,
    )
    if res_asm.returncode != 0:
        print(f"ERROR assembling episode:\n{res_asm.stdout}\n{res_asm.stderr}", file=sys.stderr)
        sys.exit(1)
    if res_asm.stdout.strip():
        print(res_asm.stdout.strip())

    if expected_dur > args.max_duration_sec:
        invalidate_step06_for_duration_violation(qa_review_path, expected_dur, args.max_duration_sec)
        err_msg = (
            f"DURATION LIMIT EXCEEDED: 04_timing.json totalDurationSec is {expected_dur:.3f}s, "
            f"exceeding the strict 2m 50s ({args.max_duration_sec:.1f}s) YouTube Shorts cap. "
            f"06_continuity_review.json has been invalidated to 'NEEDS_REASSESSMENT_AFTER_DURATION_TRIM'. "
            f"Return to Step 05 (and Step 03/04 if audio needs trimming) to tighten the video under 2m 50s, "
            f"and then MUST proceed back through Step 06 (06_VisualQA) before re-running Step 07."
        )
        (episode_dir / "07_release_info.json").write_text(
            json.dumps(
                {
                    "status": "FAIL",
                    "videoId": manifest.get("videoId", episode_dir.name),
                    "durationSec": expected_dur,
                    "maxAllowedDurationSec": args.max_duration_sec,
                    "errors": [err_msg],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        cleanup_framework_temp()
        print(f"ERROR: {err_msg}", file=sys.stderr)
        sys.exit(1)

    final_mp4 = episode_dir / "final_video.mp4"
    thumbnail_png = episode_dir / "thumbnail.png"
    rel_entry = "src/active_episode/entry_episode.tsx"

    try:
        # 1. Render master MP4
        render_cmd = [
            "bun",
            "x",
            "remotion",
            "render",
            rel_entry,
            "EpisodeVideo",
            str(final_mp4),
            "--codec=h264",
            f"--crf={args.crf}",
            "--pixel-format=yuv420p",
            "--audio-codec=aac",
            "--audio-bitrate=192k",
            "--concurrency=100%",
        ]
        print(f"Rendering master MP4 -> {final_mp4} ...")
        res_render = subprocess.run(render_cmd, cwd=str(BUILD_SCENES_DIR))
        if res_render.returncode != 0 or not final_mp4.exists():
            print("ERROR: Remotion final render failed.", file=sys.stderr)
            sys.exit(1)

        # 2. Extract thumbnail.png from Beat 0 midpoint (or custom frame) via fast ffmpeg seek (<0.1s)
        thumb_frame = args.thumbnail_frame
        if thumb_frame is None:
            if beats:
                b0 = beats[0]
                thumb_frame = int((int(b0["startFrame"]) + int(b0["endFrame"])) // 2)
            else:
                thumb_frame = min(30, total_frames - 1)

        thumb_sec = max(0.0, round(thumb_frame / float(fps), 4))
        res_thumb = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{thumb_sec:.4f}",
                "-i",
                str(final_mp4),
                "-frames:v",
                "1",
                "-update",
                "1",
                str(thumbnail_png),
            ],
            capture_output=True,
            text=True,
        )
        if res_thumb.returncode != 0 or not thumbnail_png.exists():
            subprocess.run(
                [
                    "bun",
                    "x",
                    "remotion",
                    "still",
                    rel_entry,
                    "EpisodeVideo",
                    str(thumbnail_png),
                    f"--frame={thumb_frame}",
                    "--quiet",
                ],
                cwd=str(BUILD_SCENES_DIR),
                check=True,
            )

        # 3. Verify MP4 streams via ffprobe
        probe = probe_mp4(final_mp4)
        streams = probe.get("streams", [])
        fmt = probe.get("format", {})

        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

        errors: list[str] = []
        if not v_stream:
            errors.append("Missing video stream in final_video.mp4.")
        else:
            if int(v_stream.get("width", 0)) != 1080 or int(v_stream.get("height", 0)) != 1920:
                errors.append(
                    f"Unexpected resolution: {v_stream.get('width')}x{v_stream.get('height')} (expected 1080x1920)."
                )
        if not a_stream:
            errors.append("Missing audio stream in final_video.mp4.")

        actual_dur = round(float(fmt.get("duration", 0.0)), 3)
        if abs(actual_dur - expected_dur) > 0.35:
            errors.append(
                f"Duration mismatch: final_video.mp4={actual_dur}s vs 04_timing.json={expected_dur}s."
            )
        if actual_dur > args.max_duration_sec or expected_dur > args.max_duration_sec:
            violating_dur = max(actual_dur, expected_dur)
            invalidate_step06_for_duration_violation(qa_review_path, violating_dur, args.max_duration_sec)
            errors.append(
                f"DURATION LIMIT EXCEEDED: Video duration is {violating_dur:.3f}s, exceeding the strict "
                f"2m 50s ({args.max_duration_sec:.1f}s) YouTube Shorts cap (clips > 3m 00s will NOT process as Shorts). "
                f"06_continuity_review.json has been invalidated to 'NEEDS_REASSESSMENT_AFTER_DURATION_TRIM'. "
                f"You MUST return to Step 05 (and Step 03/04 if audio needs trimming) to tighten the video under 2m 50s, "
                f"and then MUST proceed back through Step 06 (06_VisualQA) before re-running Step 07."
            )

        # Build chapter list from phase transitions
        chapters: list[dict] = []
        seen_phases: set[str] = set()
        for b in beats:
            phase = str(b.get("phase", "parable"))
            if phase not in seen_phases:
                seen_phases.add(phase)
                chapters.append(
                    {
                        "phase": phase,
                        "timestamp": format_timestamp(float(b.get("startSec", 0.0))),
                        "startSec": float(b.get("startSec", 0.0)),
                        "headerTitle": b.get("headerTitle", ""),
                    }
                )

        release_info = {
            "status": "FAIL" if errors else "PASS",
            "videoId": manifest.get("videoId", episode_dir.name),
            "title": manifest.get("title", ""),
            "seamlessLoop": is_seamless_loop,
            "mp4Path": str(final_mp4),
            "thumbnailPath": str(thumbnail_png),
            "thumbnailFrame": thumb_frame,
            "storyDurationSec": story_dur,
            "outroDurationSec": outro_dur,
            "outroFrames": outro_frames,
            "durationSec": actual_dur,
            "maxAllowedDurationSec": args.max_duration_sec,
            "storyFrames": story_frames,
            "totalFrames": total_frames,
            "fileSizeBytes": int(fmt.get("size", 0)),
            "videoCodec": v_stream.get("codec_name") if v_stream else None,
            "width": int(v_stream.get("width", 0)) if v_stream else 0,
            "height": int(v_stream.get("height", 0)) if v_stream else 0,
            "audioCodec": a_stream.get("codec_name") if a_stream else None,
            "chapters": chapters,
            "errors": errors,
        }

        (episode_dir / "07_release_info.json").write_text(
            json.dumps(release_info, indent=2), encoding="utf-8"
        )

        if errors:
            for e in errors:
                print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)

        print(
            f"FINAL RENDER PASS: {final_mp4} ({actual_dur}s, {round(release_info['fileSizeBytes'] / (1024 * 1024), 2)} MB)"
        )

    finally:
        if not args.keep_mounted:
            cleanup_framework_temp()


if __name__ == "__main__":
    main()

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf


MAX_SHORTS_DURATION_SEC = 167.5  # 167.5s cap with 2.5s optional outro (170.0s cap in seamless-loop mode)
MAX_SEAMLESS_LOOP_DURATION_SEC = 170.0
MAX_LOOP_SEAM_SILENCE_SEC = 0.25


def verify_episode_timing(
    episode_dir: Path,
    min_alignment_score: float = 0.72,
    max_duration_sec: float | None = None,
) -> dict:
    timing_path = episode_dir / "04_timing.json"
    wav_path = episode_dir / "voiceover.wav"

    errors: list[str] = []
    warnings: list[str] = []
    flagged_beats: list[dict] = []

    if not timing_path.exists():
        return {
            "status": "FAIL",
            "errors": [f"Missing timing manifest: {timing_path}"],
            "warnings": [],
            "flaggedBeats": [],
        }

    if not wav_path.exists():
        return {
            "status": "FAIL",
            "errors": [f"Missing master audio file: {wav_path}"],
            "warnings": [],
            "flaggedBeats": [],
        }

    manifest = json.loads(timing_path.read_text(encoding="utf-8"))
    seamless_loop = bool(manifest.get("seamlessLoop", False))
    effective_max_dur = (
        float(max_duration_sec)
        if max_duration_sec is not None
        else (MAX_SEAMLESS_LOOP_DURATION_SEC if seamless_loop else MAX_SHORTS_DURATION_SEC)
    )
    audio_np, sr = sf.read(str(wav_path), dtype="float32")
    if audio_np.ndim > 1:
        audio_np = np.mean(audio_np, axis=1)

    wav_dur_sec = round(float(len(audio_np) / sr), 3)
    manifest_dur_sec = float(manifest.get("totalDurationSec", 0.0))
    peak_amp = round(float(np.max(np.abs(audio_np))) if len(audio_np) > 0 else 0.0, 4)
    rms_amp = round(float(np.sqrt(np.mean(audio_np**2))) if len(audio_np) > 0 else 0.0, 4)

    if abs(wav_dur_sec - manifest_dur_sec) > 0.2:
        errors.append(
            f"Audio duration mismatch: voiceover.wav={wav_dur_sec}s vs 04_timing.json={manifest_dur_sec}s"
        )
    if wav_dur_sec > effective_max_dur or manifest_dur_sec > effective_max_dur:
        errors.append(
            f"DURATION LIMIT EXCEEDED: Episode audio is {max(wav_dur_sec, manifest_dur_sec):.3f}s, "
            f"exceeding the strict 2m 50s ({effective_max_dur:.1f}s) YouTube Shorts cap "
            f"(YouTube Shorts refuses clips > 3m 00s / 180s). Tighten 03_storyboard.json and re-synthesize."
        )
    if rms_amp < 0.015:
        errors.append(f"Master voiceover.wav is nearly silent (rms={rms_amp}).")

    if seamless_loop:
        pad_info = manifest.get("loopPaddingSec") or {}
        seam_sec = round(
            float(pad_info.get("leadInSec", 0.0)) + float(pad_info.get("tailOutSec", 0.0)),
            3,
        )
        if seam_sec > MAX_LOOP_SEAM_SILENCE_SEC:
            errors.append(
                f"Seamless loop seam silence ({seam_sec}s) exceeds {MAX_LOOP_SEAM_SILENCE_SEC}s cap; "
                f"re-run synthesize_voiceover.py with --seamless-loop."
            )

    beats = manifest.get("beats", [])
    if not beats:
        errors.append("04_timing.json contains 0 beats.")

    for beat in beats:
        b_idx = beat.get("index")
        b_id = beat.get("id", f"beat_{b_idx}")
        dur_sec = float(beat.get("durationSec", 0.0))
        dur_frames = int(beat.get("durationInFrames", 0))
        words = beat.get("words", [])
        phrases = beat.get("phrases", [])
        timeline = beat.get("stageTimeline", [])
        align_score = float(beat.get("alignmentScore", 1.0))
        wps = round(len(words) / max(0.1, dur_sec), 2)

        beat_issues: list[str] = []

        if align_score < min_alignment_score:
            beat_issues.append(
                f"Low Whisper alignment score ({align_score} < {min_alignment_score}): "
                f"expected '{beat.get('displayText', '')}' vs heard '{beat.get('whisperText', '')}'"
            )

        if wps < 1.2 or wps > 4.9:
            beat_issues.append(f"Unusual speech pacing ({wps} words/sec over {dur_sec}s)")

        # Check word frame monotonicity
        for w_i, w in enumerate(words):
            if int(w.get("endFrame", 0)) <= int(w.get("startFrame", 0)):
                errors.append(f"[{b_id}] Word #{w_i} ('{w.get('word')}') has zero/negative frame duration.")
            if w_i > 0 and int(w.get("startFrame", 0)) < int(words[w_i - 1].get("endFrame", 0)):
                errors.append(f"[{b_id}] Word #{w_i} overlaps previous word.")

        # Check phrase frame monotonicity
        for p_i, p in enumerate(phrases):
            if int(p.get("endFrame", 0)) <= int(p.get("startFrame", 0)):
                errors.append(f"[{b_id}] Phrase #{p_i} has zero/negative frame duration.")

        # Check stageTimeline contiguous coverage
        if timeline:
            if int(timeline[0].get("localStartFrame", -1)) != 0:
                errors.append(f"[{b_id}] stageTimeline cue 0 does not start at localStartFrame=0.")
            if int(timeline[-1].get("localEndFrame", -1)) != dur_frames:
                errors.append(
                    f"[{b_id}] stageTimeline final cue ends at {timeline[-1].get('localEndFrame')} != {dur_frames}."
                )
            for c_i in range(1, len(timeline)):
                prev_end = int(timeline[c_i - 1].get("localEndFrame", -1))
                curr_start = int(timeline[c_i].get("localStartFrame", -2))
                if curr_start != prev_end:
                    errors.append(
                        f"[{b_id}] stageTimeline gap/overlap between cue {c_i - 1} ({prev_end}) and cue {c_i} ({curr_start})."
                    )

        # Check envelope lengths
        pop_open = beat.get("popOpen", [])
        if len(pop_open) != dur_frames:
            errors.append(f"[{b_id}] popOpen length ({len(pop_open)}) != durationInFrames ({dur_frames}).")

        if beat_issues:
            warnings.extend([f"[{b_id}] {msg}" for msg in beat_issues])
            flagged_beats.append(
                {
                    "index": b_idx,
                    "id": b_id,
                    "alignmentScore": align_score,
                    "wordsPerSec": wps,
                    "issues": beat_issues,
                }
            )

    status = "FAIL" if errors else ("WARN" if flagged_beats else "PASS")
    retry_indices = ",".join(str(b["index"]) for b in flagged_beats)
    retry_cmd = (
        f"uv run python synthesize_voiceover.py --storyboard {episode_dir / '03_storyboard.json'} "
        f"--out-dir {episode_dir} --only-beats {retry_indices}"
        if flagged_beats
        else None
    )

    report = {
        "status": status,
        "sampleRate": sr,
        "seamlessLoop": seamless_loop,
        "audioDurationSec": wav_dur_sec,
        "manifestDurationSec": manifest_dur_sec,
        "maxAllowedDurationSec": effective_max_dur,
        "totalFrames": manifest.get("totalFrames", 0),
        "beatCount": len(beats),
        "peakAmplitude": peak_amp,
        "rmsAmplitude": rms_amp,
        "errors": errors,
        "warnings": warnings,
        "flaggedBeats": flagged_beats,
        "suggestedRetryCommand": retry_cmd,
    }

    (episode_dir / "04_verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(
        description="Verify voiceover.wav and 04_timing.json integrity, word alignment, and stageTimeline frame coverage."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id> containing voiceover.wav and 04_timing.json.",
    )
    parser.add_argument(
        "--min-alignment-score",
        type=float,
        default=0.72,
        help="Minimum Whisper token recall before flagging a beat for inspection/re-synthesis.",
    )
    parser.add_argument(
        "--max-duration-sec",
        type=float,
        default=None,
        help="Maximum allowed episode duration in seconds (default 170.0s in seamless-loop mode, 167.5s with 2.5s outro).",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    report = verify_episode_timing(episode_dir, args.min_alignment_score, args.max_duration_sec)

    print(
        f"STATUS: {report['status']} | beats={report['beatCount']} | "
        f"duration={report['audioDurationSec']}s ({report['totalFrames']} frames) | "
        f"flagged={len(report['flaggedBeats'])} | errors={len(report['errors'])}"
    )
    if report["flaggedBeats"]:
        for fb in report["flaggedBeats"]:
            print(f"  WARN beat {fb['index']} ({fb['id']}): {'; '.join(fb['issues'])}")
        print(f"  RETRY: {report['suggestedRetryCommand']}")
    if report["errors"]:
        for err in report["errors"]:
            print(f"  ERROR: {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()

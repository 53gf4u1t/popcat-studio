import React, { useMemo } from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import {
  computeBeatVisualPresence,
  StageTimelineCue,
  VisualWindow,
} from "./choreography";
import { PhraseTiming, SmoothCaption, WordTiming } from "./components/SmoothCaption";
import { LikeSubscribeOutro } from "./components/LikeSubscribeOutro";
import { SfxCue, StageChoreographyProvider } from "./components/StagePrimitives";
import { THEME } from "./theme";

export interface BeatTimingData {
  index: number;
  id: string;
  phase?: string;
  emotionalBeat?: string;
  headerTitle?: string;
  headerChip?: string;
  accentColor?: string;
  ttsText: string;
  displayText: string;
  startSec: number;
  endSec: number;
  durationSec: number;
  startFrame: number;
  endFrame: number;
  durationInFrames?: number;
  visStartFrame?: number;
  visEndFrame?: number;
  phrases: PhraseTiming[];
  words: WordTiming[];
  stageTimeline?: StageTimelineCue[];
  mouthEnvelope: number[];
  popOpen: number[];
  actorPopOpen?: Record<string, number[]>;
}

export interface BeatSceneRenderProps {
  beat: BeatTimingData;
  /** Beat-local frame (0 .. durationFrames - 1), matching stageTimeline[].localStartFrame */
  localFrame: number;
  /** Alias for localFrame (0 .. durationFrames - 1) */
  beatFrame: number;
  /** Total frames in this beat */
  durationFrames: number;
  /** Frame relative to visStartFrame when a StageCard diagram is active */
  diagramFrame: number;
  /** Duration of the active diagram window */
  visDurationFrames: number;
  /** Global mouth open state for current beat frame */
  isOpen: boolean;
  /** Slightly delayed mouth open state for secondary reactions */
  secondaryOpen: boolean;
  /** Per-actor mouth open lookup driven by Step 04's `actorPopOpen` map */
  isActorOpen: (actorId: string) => boolean;
}

export interface ShortVideoProps {
  beats: BeatTimingData[];
  audioFile?: string;
  /**
   * Relative path inside `public/` for the looping channel background track
   * (e.g. `"bgm/playful_mischief.wav"`, `"bgm/curious_wonder.wav"`, `"bgm/tense_unraveling.wav"`).
   * Pass `null` or `""` to disable background music.
   */
  bgmFile?: string | null;
  /** Whether to fire the signature Frame-0 Popcat `"pop!"` sonic hook before narration begins (defaults to `!seamlessLoop`) */
  enableOpeningPop?: boolean;
  /**
   * When true (and `includeOutro` is false), configures BGM and Frame-0 audio for a seamless
   * end-to-start YouTube Shorts loop (no fade-out dead air at the end and no mid-sentence Frame-0 pop).
   */
  seamlessLoop?: boolean;
  renderBeat: (props: BeatSceneRenderProps) => React.ReactNode;
  /** Whether to append the templated Like & Subscribe outro after the final story beat */
  includeOutro?: boolean;
  /** Duration of the Like & Subscribe outro in frames (default 150 = 2.5s @ 60fps) */
  outroDurationFrames?: number;
}

/**
 * Precomputes a C1-smooth per-frame BGM gain curve (`0..totalFrames-1`) with:
 * - Lookahead (`8f` = 133ms) + hold (`14f` = 233ms) speech gating so normal intra-sentence
 *   word gaps stay bridged with zero distracting mid-sentence pumping.
 * - Active narration ducking (`0.11` = -37.5 dBFS RMS -> +24 dB Voiceover-to-BGM dominance).
 * - Inter-line pause warmth (`0.175` = -33.4 dBFS RMS -> eliminates dead air between beats).
 * - In standard outro mode: celebratory outro lift (`0.24`) + smooth `36f` (0.60s) fade-out.
 * - In `seamlessLoop` mode: continuous wrap-around energy at `0` and `totalFrames-1` (no fade-out dip)
 *   so the final sentence loops invisibly back into Beat 0.
 */
function buildBgmVolumeCurve(
  beats: BeatTimingData[] | undefined,
  storyEndFrame: number,
  totalFrames: number,
  seamlessLoop: boolean = false
): Float32Array {
  const n = Math.max(1, totalFrames);
  const rawSpeech = new Float32Array(n);

  if (beats && beats.length > 0 && storyEndFrame > 0) {
    const maxStoryIdx = Math.min(n - 1, storyEndFrame - 1);
    const markSpeechWindow = (startF: number, endF: number) => {
      const lo = Math.max(0, Math.min(maxStoryIdx, startF - 8));
      const hi = Math.max(0, Math.min(maxStoryIdx, endF + 14));
      for (let i = lo; i <= hi; i++) {
        rawSpeech[i] = 1;
      }
    };

    for (const b of beats) {
      if (b.words && b.words.length > 0) {
        for (const w of b.words) {
          markSpeechWindow(
            Math.floor(w.startSec * 60),
            Math.ceil(w.endSec * 60)
          );
        }
      }
      const envLen = Math.max(
        b.mouthEnvelope?.length ?? 0,
        b.popOpen?.length ?? 0
      );
      for (let lf = 0; lf < envLen; lf++) {
        if ((b.mouthEnvelope?.[lf] ?? 0) > 0.08 || b.popOpen?.[lf]) {
          const gf = b.startFrame + lf;
          markSpeechWindow(gf, gf);
        }
      }
    }
  }

  // Two-pass O(N) sliding box filter (radius=12 -> 49-frame triangular kernel) for velvet transitions
  const smoothPass = (src: Float32Array, radius: number): Float32Array => {
    const dst = new Float32Array(src.length);
    let sum = 0;
    let count = 0;
    for (let i = 0; i <= Math.min(src.length - 1, radius); i++) {
      sum += src[i];
      count++;
    }
    for (let i = 0; i < src.length; i++) {
      dst[i] = count > 0 ? sum / count : 0;
      const addIdx = i + radius + 1;
      if (addIdx < src.length) {
        sum += src[addIdx];
        count++;
      }
      const remIdx = i - radius;
      if (remIdx >= 0) {
        sum -= src[remIdx];
        count--;
      }
    }
    return dst;
  };

  const smoothedSpeech = smoothPass(smoothPass(rawSpeech, 12), 12);

  const DUCKED_SPEECH_VOL = 0.11;
  const PAUSE_FILL_VOL = 0.175;
  const OUTRO_VOL = 0.24;
  const FADE_IN_FRAMES = 12;
  const FADE_OUT_FRAMES = 36;

  const curve = new Float32Array(n);
  for (let f = 0; f < n; f++) {
    let vol: number;
    if (f < storyEndFrame) {
      const s = smoothedSpeech[f];
      vol = PAUSE_FILL_VOL - s * (PAUSE_FILL_VOL - DUCKED_SPEECH_VOL);
    } else {
      const outroElapsed = f - storyEndFrame;
      const u = Math.min(1, Math.max(0, outroElapsed / 24));
      const smoothU = u * u * (3 - 2 * u);
      vol = PAUSE_FILL_VOL + smoothU * (OUTRO_VOL - PAUSE_FILL_VOL);
    }

    if (seamlessLoop) {
      // Seamless loop: preserve continuous BGM energy across the wrap seam (n-1 -> 0) with only a 2f micro click-guard
      if (f < 2) {
        vol *= 0.85 + 0.15 * (f / 2);
      }
      const remaining = n - 1 - f;
      if (remaining < 2) {
        vol *= 0.85 + 0.15 * (remaining / 2);
      }
    } else {
      // Gentle 0.20s fade-in from 40% -> 100% so Frame-0 Popcat pop cuts through cleanly with zero click
      if (f < FADE_IN_FRAMES) {
        const uIn = f / FADE_IN_FRAMES;
        vol *= 0.4 + 0.6 * uIn;
      }

      // Smooth 0.60s cosine-like fade-out at the end of the video
      const remaining = n - 1 - f;
      if (remaining < FADE_OUT_FRAMES) {
        const uOut = Math.max(0, remaining / FADE_OUT_FRAMES);
        vol *= uOut * uOut * (3 - 2 * uOut);
      }
    }

    curve[f] = vol;
  }

  return curve;
}

export const ShortVideo: React.FC<ShortVideoProps> = ({
  beats,
  audioFile = "voiceover.wav",
  bgmFile = "bgm/playful_mischief.wav",
  enableOpeningPop,
  seamlessLoop = false,
  renderBeat,
  includeOutro = false,
  outroDurationFrames = 150,
}) => {
  const frame = useCurrentFrame();
  const activeSeamlessLoop = Boolean(seamlessLoop && !includeOutro);
  const resolvedOpeningPop =
    enableOpeningPop !== undefined ? enableOpeningPop : !activeSeamlessLoop;

  const storyEndFrame =
    beats && beats.length > 0 ? Math.max(...beats.map((b) => b.endFrame)) : 0;
  const totalCompositionFrames =
    storyEndFrame + (includeOutro ? Math.max(0, outroDurationFrames) : 0);

  const bgmVolumeCurve = useMemo(
    () =>
      buildBgmVolumeCurve(
        beats,
        storyEndFrame,
        totalCompositionFrames,
        activeSeamlessLoop
      ),
    [beats, storyEndFrame, totalCompositionFrames, activeSeamlessLoop]
  );

  if (!beats || beats.length === 0) {
    return <AbsoluteFill style={{ backgroundColor: THEME.bgCanvas }} />;
  }

  const inOutro = includeOutro && frame >= storyEndFrame;

  let activeBeat: BeatTimingData = beats[0];
  for (const b of beats) {
    if (frame >= b.startFrame && frame < b.endFrame) {
      activeBeat = b;
      break;
    }
    if (frame >= b.endFrame) {
      activeBeat = b;
    }
  }

  const localFrame = Math.max(0, frame - activeBeat.startFrame);
  const beatDuration = Math.max(
    1,
    activeBeat.durationInFrames ?? activeBeat.endFrame - activeBeat.startFrame
  );

  const customWindow: VisualWindow | undefined =
    typeof activeBeat.visStartFrame === "number" &&
    typeof activeBeat.visEndFrame === "number"
      ? {
          visStartFrame: activeBeat.visStartFrame,
          visEndFrame: activeBeat.visEndFrame,
        }
      : undefined;

  const choreography = computeBeatVisualPresence(
    localFrame,
    beatDuration,
    customWindow
  );

  const popIdx = Math.min(
    Math.max(0, localFrame),
    Math.max(0, activeBeat.popOpen.length - 1)
  );
  const isOpen = Boolean(activeBeat.popOpen[popIdx]);

  const secondaryIdx = Math.min(
    Math.max(0, localFrame - 4),
    Math.max(0, activeBeat.popOpen.length - 1)
  );
  const secondaryOpen = Boolean(activeBeat.popOpen[secondaryIdx]);

  const isActorOpen = (actorId: string): boolean => {
    const key = actorId.trim().toLowerCase();
    const actorArr =
      activeBeat.actorPopOpen?.[key] ?? activeBeat.actorPopOpen?.[actorId];
    if (actorArr && actorArr.length > 0) {
      const idx = Math.min(Math.max(0, localFrame), actorArr.length - 1);
      return Boolean(actorArr[idx]);
    }
    return key === "bob" ? isOpen : false;
  };

  return (
    <AbsoluteFill
      style={{
        backgroundColor: THEME.bgCanvas,
        backgroundImage: `radial-gradient(${THEME.shadow} 2px, transparent 2px)`,
        backgroundSize: "36px 36px",
        overflow: "hidden",
      }}
    >
      {bgmFile && totalCompositionFrames > 0 && (
        <Sequence
          from={0}
          durationInFrames={totalCompositionFrames}
          layout="none"
        >
          <Audio
            src={staticFile(bgmFile)}
            loop
            loopVolumeCurveBehavior="extend"
            volume={(f) =>
              bgmVolumeCurve[
                Math.min(
                  Math.max(0, Math.round(f)),
                  bgmVolumeCurve.length - 1
                )
              ] ?? 0.11
            }
          />
        </Sequence>
      )}

      {resolvedOpeningPop && <SfxCue sound="popcat" frame={0} volume={0.34} />}

      {audioFile && (
        <Sequence from={0} durationInFrames={storyEndFrame} layout="none">
          <Audio src={staticFile(audioFile)} />
        </Sequence>
      )}

      {!inOutro ? (
        <>
          <StageChoreographyProvider value={choreography}>
            <Sequence
              key={activeBeat.id}
              from={activeBeat.startFrame}
              durationInFrames={beatDuration}
              layout="none"
            >
              {renderBeat({
                beat: activeBeat,
                localFrame,
                beatFrame: localFrame,
                durationFrames: beatDuration,
                diagramFrame: choreography.diagramFrame,
                visDurationFrames: choreography.visDurationFrames,
                isOpen,
                secondaryOpen,
                isActorOpen,
              })}
            </Sequence>
          </StageChoreographyProvider>

          <SmoothCaption phrases={activeBeat.phrases} globalFrame={frame} />
        </>
      ) : (
        <Sequence
          key="__outro_like_subscribe__"
          from={storyEndFrame}
          durationInFrames={outroDurationFrames}
          layout="none"
        >
          <LikeSubscribeOutro durationFrames={outroDurationFrames} />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};

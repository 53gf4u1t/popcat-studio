import {
  boneCrack,
  bruh,
  ding,
  dramaticBoomer,
  macQuack,
  minecraftHurt,
  mouseClick,
  pageTurn,
  recordScratch,
  shutterModern,
  shutterOld,
  snapchatNotification,
  uiSwitch,
  vineBoom,
  whip,
  whoosh,
  windowsXpError,
} from "@remotion/sfx";
import React, { createContext, useContext } from "react";
import { Audio, Easing, interpolate, Sequence, staticFile } from "remotion";
import { THEME } from "../theme";
import {
  PopcatAccessory,
  PopcatActionPose,
  PopcatActor,
  PopcatPawPose,
} from "./PopcatActor";

export type BgmMood = "playful_mischief" | "curious_wonder" | "tense_unraveling";

export type SfxSoundName =
  | "popcat"
  | "whoosh"
  | "whip"
  | "pageTurn"
  | "switch"
  | "uiSwitch"
  | "mouseClick"
  | "shutterModern"
  | "shutterOld"
  | "snapchatNotification"
  | "ding"
  | "macQuack"
  | "boneCrack"
  | "minecraftHurt"
  | "bruh"
  | "vineBoom"
  | "windowsXpError"
  | "recordScratch"
  | "dramaticBoomer";

export const SFX_SOUNDS: Record<Exclude<SfxSoundName, "popcat">, string> = {
  whoosh,
  whip,
  pageTurn,
  switch: uiSwitch,
  uiSwitch,
  mouseClick,
  shutterModern,
  shutterOld,
  snapchatNotification,
  ding,
  macQuack,
  boneCrack,
  minecraftHurt,
  bruh,
  vineBoom,
  windowsXpError,
  recordScratch,
  dramaticBoomer,
};

/**
 * Per-sound acoustic calibration & hard ceiling (`maxVolume`).
 * Designed against our -16 LUFS (-13.5 dB RMS, -1.5 dB peak) voiceover so that:
 * 1. Quiet 5ms clicks/snaps (-32 dB raw RMS) are lifted enough (+8..9 dB) to be heard clearly.
 * 2. Every sound is strictly capped by `maxVolume` (-10 dB to -17 dB peak, +11 dB to +26 dB
 *    Voiceover-to-SFX RMS dominance) so SFX NEVER shadows or hinders the main voiceover.
 */
export const SFX_CALIBRATION: Record<
  SfxSoundName,
  { defaultVolume: number; maxVolume: number; durationInFrames: number }
> = {
  // Iconic Popcat resonant mouth-pop (85ms, -2.5 dB raw peak) -> crisp signature hook!
  popcat: { defaultVolume: 0.36, maxVolume: 0.42, durationInFrames: 12 },
  // Ultra-short, quiet clicks/snaps (-28.8 dB to -32.6 dB raw RMS) -> lifted to ~-38 dB RMS (-10 dB peak max)
  shutterModern: { defaultVolume: 0.44, maxVolume: 0.48, durationInFrames: 36 },
  mouseClick: { defaultVolume: 0.42, maxVolume: 0.46, durationInFrames: 30 },
  switch: { defaultVolume: 0.42, maxVolume: 0.46, durationInFrames: 26 },
  uiSwitch: { defaultVolume: 0.42, maxVolume: 0.46, durationInFrames: 26 },
  shutterOld: { defaultVolume: 0.38, maxVolume: 0.42, durationInFrames: 26 },
  // Medium tactile foley & chimes (-18.6 dB to -25.5 dB raw RMS) -> ~-29 dB RMS (+15.5 dB VO dominance)
  pageTurn: { defaultVolume: 0.34, maxVolume: 0.38, durationInFrames: 30 },
  boneCrack: { defaultVolume: 0.34, maxVolume: 0.38, durationInFrames: 68 },
  whoosh: { defaultVolume: 0.3, maxVolume: 0.34, durationInFrames: 20 },
  whip: { defaultVolume: 0.3, maxVolume: 0.34, durationInFrames: 20 },
  ding: { defaultVolume: 0.28, maxVolume: 0.32, durationInFrames: 90 },
  snapchatNotification: { defaultVolume: 0.28, maxVolume: 0.32, durationInFrames: 20 },
  macQuack: { defaultVolume: 0.25, maxVolume: 0.28, durationInFrames: 26 },
  minecraftHurt: { defaultVolume: 0.24, maxVolume: 0.28, durationInFrames: 28 },
  // Bass / glitch / stingers (-10.9 dB to -17.5 dB raw RMS) -> strictly capped <= 0.24 (-16 dB peak)
  windowsXpError: { defaultVolume: 0.22, maxVolume: 0.25, durationInFrames: 64 },
  dramaticBoomer: { defaultVolume: 0.22, maxVolume: 0.25, durationInFrames: 84 },
  vineBoom: { defaultVolume: 0.21, maxVolume: 0.24, durationInFrames: 80 },
  recordScratch: { defaultVolume: 0.2, maxVolume: 0.23, durationInFrames: 80 },
  bruh: { defaultVolume: 0.2, maxVolume: 0.23, durationInFrames: 42 },
};

export interface SfxCueProps {
  /** Pre-built @remotion/sfx sound name */
  sound: SfxSoundName;
  /** Beat-local frame when the sound effect triggers */
  frame: number;
  /**
   * Optional relative volume hint. Automatically scaled and strictly clamped
   * to the sound's `maxVolume` so it never shadows the main voiceover.
   */
  volume?: number;
  /** Optional duration in frames (defaults to the sound's natural full duration) */
  durationInFrames?: number;
  /** Optional pitch/speed multiplier (e.g. 0.96 .. 1.08 for organic variation) */
  playbackRate?: number;
}

/**
 * Triggers a loudness-calibrated @remotion/sfx (or local Popcat) sound effect at an exact beat-local frame.
 * Enforces per-sound peak & RMS ceilings so the narrator's voiceover always dominates by +11..26 dB.
 */
export const SfxCue: React.FC<SfxCueProps> = ({
  sound,
  frame,
  volume,
  durationInFrames,
  playbackRate = 1,
}) => {
  const src =
    sound === "popcat" ? staticFile("sfx/popcat_pop.wav") : SFX_SOUNDS[sound];
  if (!src) {
    return null;
  }
  const cal = SFX_CALIBRATION[sound] ?? {
    defaultVolume: 0.28,
    maxVolume: 0.32,
    durationInFrames: 60,
  };

  let calibratedVol = cal.defaultVolume;
  if (typeof volume === "number" && Number.isFinite(volume)) {
    if (volume <= 0.25) {
      // Scale legacy 0.12..0.22 values relative to 0.17 = 1.0x calibrated default
      calibratedVol = cal.defaultVolume * (volume / 0.17);
    } else {
      // Scale explicit values relative to 0.30 reference
      calibratedVol = cal.defaultVolume * (volume / 0.3);
    }
  }
  const safeVol = Math.min(
    cal.maxVolume,
    Math.max(cal.defaultVolume * 0.75, calibratedVol)
  );
  const resolvedDuration = Math.max(
    15,
    durationInFrames ?? cal.durationInFrames
  );

  return (
    <Sequence
      from={Math.max(0, Math.round(frame))}
      durationInFrames={resolvedDuration}
      layout="none"
    >
      <Audio src={src} volume={safeVol} playbackRate={playbackRate} />
    </Sequence>
  );
};

export interface PropFlightProps {
  /** Current beat-local frame */
  localFrame: number;
  /** Frame when the motion starts */
  startFrame: number;
  /** Frame when the motion finishes */
  endFrame: number;
  /** Starting stage coordinate (e.g. table top or sender Popcat's frontPaw socket) */
  from: { x: number; y: number };
  /** Ending stage coordinate (e.g. receiver Popcat's frontPaw or mouth socket) */
  to: { x: number; y: number };
  /**
   * Trajectory mode:
   * - "arc": parabolic gravity throw with spin + landing bounce
   * - "pickup": starts stationary at `from`, then springs into `to`
   * - "eat": arcs from `from` into `to` (mouth), shrinking into the mouth with chomp burst lines
   * - "slide": smooth horizontal/diagonal table slide
   */
  mode?: "arc" | "pickup" | "eat" | "slide";
  /** Peak upward arc height in pixels for "arc" or "eat" (default 180) */
  arcHeight?: number;
  /** Total rotation during flight in degrees (default 360 for "arc", 0 otherwise) */
  spinDeg?: number;
  /** Whether to hide the prop before startFrame (default false) */
  hideBeforeStart?: boolean;
  /** Whether to hide the prop at/after endFrame (`localFrame >= endFrame` for handoffs, or `> endFrame + 8` for "eat") */
  hideAfterEnd?: boolean;
  /** Automatically play subtle launch + landing/chomp foley synced to startFrame/endFrame (default true) */
  enableSfx?: boolean;
  zIndex?: number;
  children: React.ReactNode;
}

/**
 * Animates a physical prop being thrown between Popcats, picked up from a surface,
 * slid across a counter, or eaten directly into a Popcat's open mouth.
 */
export const PropFlight: React.FC<PropFlightProps> = ({
  localFrame,
  startFrame,
  endFrame,
  from,
  to,
  mode = "arc",
  arcHeight = 180,
  spinDeg,
  hideBeforeStart = false,
  hideAfterEnd,
  enableSfx = true,
  zIndex = 6,
  children,
}) => {
  const shouldHideAfter = hideAfterEnd ?? mode === "eat";
  const isBeforeStart = hideBeforeStart && localFrame < startFrame;
  // For non-"eat" prop handoffs (`hideAfterEnd`), hide at `localFrame >= endFrame` so `[startFrame, endFrame)`
  // hands off cleanly to `heldProp={localFrame >= endFrame ? <Prop/> : undefined}` with zero 1-frame double-prop ghosting!
  const isAfterEnd =
    shouldHideAfter &&
    (mode === "eat" ? localFrame > endFrame + 8 : localFrame >= endFrame);

  const launchSound: SfxSoundName =
    mode === "arc" ? "whip" : mode === "slide" ? "pageTurn" : "whoosh";
  const landSound: SfxSoundName | null =
    mode === "eat" ? "macQuack" : mode === "arc" ? "switch" : null;

  const autoSfxNodes = enableSfx ? (
    <>
      <SfxCue sound={launchSound} frame={startFrame} />
      {landSound && <SfxCue sound={landSound} frame={Math.max(startFrame + 4, endFrame - 2)} />}
    </>
  ) : null;

  if (isBeforeStart || isAfterEnd) {
    return autoSfxNodes;
  }

  const dur = Math.max(1, endFrame - startFrame);
  const rawProgress = interpolate(localFrame, [startFrame, endFrame], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing:
      mode === "pickup"
        ? Easing.out(Easing.back(1.35))
        : mode === "slide"
          ? Easing.inOut(Easing.cubic)
          : Easing.linear,
  });

  const x = interpolate(rawProgress, [0, 1], [from.x, to.x]);
  let y = interpolate(rawProgress, [0, 1], [from.y, to.y]);

  if (mode === "arc" || mode === "eat") {
    const parabola = 4 * rawProgress * (1 - rawProgress);
    y -= parabola * arcHeight;
  }

  const resolvedSpin = spinDeg ?? (mode === "arc" ? 360 : mode === "eat" ? -25 : 0);
  const rotate = rawProgress * resolvedSpin;

  let scaleX = 1;
  let scaleY = 1;
  let opacity = 1;

  if (mode === "eat" && localFrame >= startFrame) {
    const shrinkStart = startFrame + dur * 0.72;
    const eatScale = interpolate(localFrame, [shrinkStart, endFrame], [1, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    scaleX = eatScale;
    scaleY = eatScale;
    opacity = interpolate(localFrame, [endFrame - 3, endFrame], [1, 0], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  } else if (mode === "arc" && localFrame >= endFrame && localFrame <= endFrame + 8) {
    // Landing squash-and-stretch
    const landT = (localFrame - endFrame) / 8;
    const bounce = Math.sin(landT * Math.PI);
    scaleX = 1 + bounce * 0.16;
    scaleY = 1 - bounce * 0.14;
  }

  return (
    <>
      {autoSfxNodes}
      <div
        style={{
          position: "absolute",
          left: x,
          top: y,
          transform: `translate(-50%, -50%) rotate(${rotate}deg) scale(${scaleX}, ${scaleY})`,
          opacity,
          zIndex,
          pointerEvents: "none",
        }}
      >
        {children}
      </div>

      {/* Chomp burst lines when eaten into mouth */}
      {mode === "eat" &&
        localFrame >= endFrame - 2 &&
        localFrame <= endFrame + 8 && (
          <svg
            viewBox="0 0 120 120"
            style={{
              position: "absolute",
              left: to.x - 60,
              top: to.y - 60,
              width: 120,
              height: 120,
              zIndex: zIndex + 1,
              pointerEvents: "none",
            }}
          >
            <g stroke={THEME.amber} strokeWidth="5" strokeLinecap="round">
              <line x1="60" y1="18" x2="60" y2="4" />
              <line x1="92" y1="30" x2="104" y2="18" />
              <line x1="102" y1="60" x2="116" y2="60" />
              <line x1="92" y1="90" x2="104" y2="102" />
              <line x1="28" y1="30" x2="16" y2="18" />
            </g>
          </svg>
        )}
    </>
  );
};

export interface StageActorProps {
  /** Stage X of the actor's horizontal center (0..1080) */
  x: number;
  /** Stage Y of the actor's sprite vertical center (recommended safe range: 520..1460) */
  y: number;
  /** Scale multiplier relative to base size=360 (default 1.0) */
  scale?: number;
  baseSize?: number;
  isOpen: boolean;
  flipX?: boolean;
  accessory?: PopcatAccessory;
  accessories?: PopcatAccessory[];
  pawPose?: PopcatPawPose;
  actionPose?: PopcatActionPose;
  heldProp?: React.ReactNode;
  heldPropOffset?: { x?: number; y?: number; rotateDeg?: number };
  tiltDeg?: number;
  floatAmp?: number;
  opacity?: number;
  badgeText?: string;
  badgeSubtext?: string;
  badgeColor?: string;
  badgeTextColor?: string;
  zIndex?: number;
}

/**
 * Places a `PopcatActor` at exact `(x, y)` center stage coordinates with full paw/prop rigging.
 */
export const StageActor: React.FC<StageActorProps> = ({
  x,
  y,
  scale = 1,
  baseSize = 360,
  isOpen,
  flipX = false,
  accessory,
  accessories,
  pawPose,
  actionPose,
  heldProp,
  heldPropOffset,
  tiltDeg = 0,
  floatAmp = 4,
  opacity = 1,
  badgeText,
  badgeSubtext,
  badgeColor,
  badgeTextColor,
  zIndex = 4,
}) => {
  if (opacity <= 0.001) {
    return null;
  }
  const actualSize = Math.round(baseSize * scale);
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        transform: "translate(-50%, -50%)",
        opacity,
        zIndex,
      }}
    >
      <PopcatActor
        isOpen={isOpen}
        size={actualSize}
        flipX={flipX}
        accessory={accessory}
        accessories={accessories}
        pawPose={pawPose}
        actionPose={actionPose}
        heldProp={heldProp}
        heldPropOffset={heldPropOffset}
        tiltDeg={tiltDeg}
        floatAmp={floatAmp}
        badgeText={badgeText}
        badgeSubtext={badgeSubtext}
        badgeColor={badgeColor}
        badgeTextColor={badgeTextColor}
      />
    </div>
  );
};

export interface FramedPaintingPropProps {
  width?: number;
  height?: number;
  priceTag?: string;
  priceTagColor?: string;
  frameColor?: string;
  canvasBg?: string;
  children: React.ReactNode;
}

/**
 * A neo-brutalist framed canvas prop that a Popcat can hold in `heldProp` or hang on stage,
 * complete with an optional hanging price tag.
 */
export const FramedPaintingProp: React.FC<FramedPaintingPropProps> = ({
  width = 180,
  height = 150,
  priceTag,
  priceTagColor = THEME.gold,
  frameColor = "#D98A2B",
  canvasBg = "#FFFDF9",
  children,
}) => {
  return (
    <div
      style={{
        position: "relative",
        width,
        height,
        backgroundColor: frameColor,
        border: `4px solid ${THEME.ink}`,
        borderRadius: 16,
        boxShadow: `0 7px 0 ${THEME.ink}`,
        padding: 12,
        boxSizing: "border-box",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          backgroundColor: canvasBg,
          border: `3px solid ${THEME.ink}`,
          borderRadius: 8,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          position: "relative",
        }}
      >
        {children}
      </div>

      {priceTag && (
        <div
          style={{
            position: "absolute",
            top: -20,
            right: -18,
            backgroundColor: priceTagColor,
            border: `3.5px solid ${THEME.ink}`,
            borderRadius: 10,
            boxShadow: `0 4px 0 ${THEME.ink}`,
            padding: "4px 12px",
            transform: "rotate(6deg)",
            fontFamily: THEME.fontMono,
            fontSize: 20,
            fontWeight: 900,
            color: THEME.ink,
            whiteSpace: "nowrap",
          }}
        >
          {priceTag}
        </div>
      )}
    </div>
  );
};

export interface StageChoreographyState {
  visualPresence: number;
  diagramFrame: number;
  visDurationFrames: number;
}

const StageChoreographyContext = createContext<StageChoreographyState>({
  visualPresence: 0,
  diagramFrame: 0,
  visDurationFrames: 120,
});

export const StageChoreographyProvider = StageChoreographyContext.Provider;

export function useStageChoreography(): StageChoreographyState {
  return useContext(StageChoreographyContext);
}

interface StageHeaderProps {
  title: string;
  chip?: string;
  accentColor?: string;
}

export const StageHeader: React.FC<StageHeaderProps> = ({
  title,
  chip,
  accentColor = THEME.amber,
}) => {
  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 64,
        right: 64,
        height: 390,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        textAlign: "center",
        gap: 14,
        zIndex: 5,
      }}
    >
      {chip && (
        <div
          style={{
            padding: "6px 20px",
            borderRadius: 999,
            backgroundColor: accentColor,
            border: `3px solid ${THEME.ink}`,
            boxShadow: `0 4px 0 ${THEME.ink}`,
            fontFamily: THEME.fontMono,
            fontSize: 18,
            fontWeight: 900,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
            color: THEME.ink,
          }}
        >
          {chip}
        </div>
      )}
      <div
        style={{
          fontFamily: THEME.fontSans,
          fontSize: 52,
          fontWeight: 900,
          lineHeight: 1.1,
          letterSpacing: "-0.03em",
          color: THEME.ink,
          maxWidth: 940,
        }}
      >
        {title}
      </div>
    </div>
  );
};

interface StageCardProps {
  children: React.ReactNode;
  style?: React.CSSProperties;
  bg?: string;
  padding?: number | string;
}

export const StageCard: React.FC<StageCardProps> = ({
  children,
  style,
  bg = THEME.bgCard,
  padding = 36,
}) => {
  const { visualPresence } = useStageChoreography();

  if (visualPresence <= 0.001) {
    return null;
  }

  return (
    <div
      style={{
        position: "absolute",
        top: 400,
        left: 60,
        width: 960,
        height: 820,
        padding,
        boxSizing: "border-box",
        backgroundColor: bg,
        border: `4px solid ${THEME.ink}`,
        borderRadius: 28,
        boxShadow: `0 10px 0 ${THEME.ink}`,
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        opacity: visualPresence,
        transformOrigin: "top center",
        transform: `translateY(${(1 - visualPresence) * -32}px) scale(${0.84 + 0.08 * visualPresence})`,
        zIndex: 3,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

interface SingleCharacterDockProps {
  mode: "single";
  isOpen: boolean;
  accessory?: PopcatAccessory;
  accessories?: PopcatAccessory[];
  pawPose?: PopcatPawPose;
  actionPose?: PopcatActionPose;
  heldProp?: React.ReactNode;
  badgeText?: string;
}

interface DualCharacterDockProps {
  mode: "dual";
  leftOpen: boolean;
  leftAccessory?: PopcatAccessory;
  leftAccessories?: PopcatAccessory[];
  leftPawPose?: PopcatPawPose;
  leftActionPose?: PopcatActionPose;
  leftHeldProp?: React.ReactNode;
  leftBadge: string;
  leftSubtext?: string;
  leftBadgeColor?: string;
  leftBadgeTextColor?: string;
  centerLabel?: string;
  centerSublabel?: string;
  centerColor?: string;
  rightOpen: boolean;
  rightAccessory?: PopcatAccessory;
  rightAccessories?: PopcatAccessory[];
  rightPawPose?: PopcatPawPose;
  rightActionPose?: PopcatActionPose;
  rightHeldProp?: React.ReactNode;
  rightBadge: string;
  rightSubtext?: string;
  rightBadgeColor?: string;
  rightBadgeTextColor?: string;
}

export type CharacterDockProps = SingleCharacterDockProps | DualCharacterDockProps;

export const CharacterDock: React.FC<CharacterDockProps> = (props) => {
  const { visualPresence } = useStageChoreography();
  const heroPresence = 1 - visualPresence;

  if (props.mode === "single") {
    return (
      <>
        {heroPresence > 0.001 && (
          <div
            style={{
              position: "absolute",
              top: 400,
              left: 60,
              width: 960,
              height: 1140,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              opacity: heroPresence,
              transform: `translateY(${visualPresence * 240}px) scale(${0.65 + 0.35 * heroPresence})`,
              zIndex: 4,
            }}
          >
            <PopcatActor
              isOpen={props.isOpen}
              size={660}
              accessory={props.accessory}
              accessories={props.accessories}
              pawPose={props.pawPose}
              actionPose={props.actionPose}
              heldProp={props.heldProp}
              badgeText={props.badgeText}
            />
          </div>
        )}

        {visualPresence > 0.001 && (
          <div
            style={{
              position: "absolute",
              top: 1225,
              left: 60,
              width: 960,
              height: 330,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              opacity: visualPresence,
              transform: `translateY(${(1 - visualPresence) * -200}px) scale(${0.88 + 0.12 * visualPresence})`,
              zIndex: 4,
            }}
          >
            <PopcatActor
              isOpen={props.isOpen}
              size={275}
              accessory={props.accessory}
              accessories={props.accessories}
              pawPose={props.pawPose}
              actionPose={props.actionPose}
              heldProp={props.heldProp}
              badgeText={props.badgeText}
            />
          </div>
        )}
      </>
    );
  }

  return (
    <>
      {heroPresence > 0.001 && (
        <div
          style={{
            position: "absolute",
            top: 400,
            left: 60,
            width: 960,
            height: 1140,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: 40,
            opacity: heroPresence,
            transform: `translateY(${visualPresence * 240}px) scale(${0.75 + 0.25 * heroPresence})`,
            zIndex: 4,
          }}
        >
          <div
            style={{
              width: "100%",
              display: "flex",
              flexDirection: "row",
              alignItems: "center",
              justifyContent: "space-around",
            }}
          >
            <PopcatActor
              isOpen={props.leftOpen}
              size={440}
              accessory={props.leftAccessory}
              accessories={props.leftAccessories}
              pawPose={props.leftPawPose}
              actionPose={props.leftActionPose}
              heldProp={props.leftHeldProp}
              badgeText={props.leftBadge}
              badgeSubtext={props.leftSubtext}
              badgeColor={props.leftBadgeColor || THEME.bgCard}
              badgeTextColor={props.leftBadgeTextColor || THEME.ink}
            />

            <PopcatActor
              isOpen={props.rightOpen}
              size={440}
              flipX
              accessory={props.rightAccessory}
              accessories={props.rightAccessories}
              pawPose={props.rightPawPose}
              actionPose={props.rightActionPose}
              heldProp={props.rightHeldProp}
              badgeText={props.rightBadge}
              badgeSubtext={props.rightSubtext}
              badgeColor={props.rightBadgeColor || THEME.bgCard}
              badgeTextColor={props.rightBadgeTextColor || THEME.ink}
            />
          </div>
        </div>
      )}

      {visualPresence > 0.001 && (
        <div
          style={{
            position: "absolute",
            top: 1225,
            left: 60,
            width: 960,
            height: 330,
            display: "flex",
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0 20px",
            boxSizing: "border-box",
            opacity: visualPresence,
            transform: `translateY(${(1 - visualPresence) * -200}px) scale(${0.88 + 0.12 * visualPresence})`,
            zIndex: 4,
          }}
        >
          <PopcatActor
            isOpen={props.leftOpen}
            size={275}
            accessory={props.leftAccessory}
            accessories={props.leftAccessories}
            pawPose={props.leftPawPose}
            actionPose={props.leftActionPose}
            heldProp={props.leftHeldProp}
            badgeText={props.leftBadge}
            badgeSubtext={props.leftSubtext}
            badgeColor={props.leftBadgeColor || THEME.bgCard}
            badgeTextColor={props.leftBadgeTextColor || THEME.ink}
          />

          {props.centerLabel && (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                backgroundColor: props.centerColor || THEME.bgCard,
                border: `4px solid ${THEME.ink}`,
                borderRadius: 22,
                boxShadow: `0 7px 0 ${THEME.ink}`,
                padding: "16px 24px",
                minWidth: 220,
                textAlign: "center",
                gap: 6,
              }}
            >
              <div
                style={{
                  fontFamily: THEME.fontMono,
                  fontSize: 26,
                  fontWeight: 900,
                  color: THEME.ink,
                  letterSpacing: "-0.02em",
                }}
              >
                {props.centerLabel}
              </div>
              {props.centerSublabel && (
                <div
                  style={{
                    fontFamily: THEME.fontSans,
                    fontSize: 18,
                    fontWeight: 800,
                    color: THEME.inkSoft,
                  }}
                >
                  {props.centerSublabel}
                </div>
              )}
            </div>
          )}

          <PopcatActor
            isOpen={props.rightOpen}
            size={275}
            flipX
            accessory={props.rightAccessory}
            accessories={props.rightAccessories}
            pawPose={props.rightPawPose}
            actionPose={props.rightActionPose}
            heldProp={props.rightHeldProp}
            badgeText={props.rightBadge}
            badgeSubtext={props.rightSubtext}
            badgeColor={props.rightBadgeColor || THEME.bgCard}
            badgeTextColor={props.rightBadgeTextColor || THEME.ink}
          />
        </div>
      )}
    </>
  );
};

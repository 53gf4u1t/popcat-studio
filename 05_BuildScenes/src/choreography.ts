import { Easing, interpolate } from "remotion";
import {
  PopcatAccessory,
  PopcatActionPose,
  PopcatPawPose,
} from "./components/PopcatActor";

export interface VisualWindow {
  /** Local frame within the beat when the visual diagram begins entering */
  visStartFrame: number;
  /** Local frame within the beat when the visual diagram begins exiting */
  visEndFrame: number;
}

export interface TimelineActorCue {
  actorId: string;
  name?: string;
  x: number;
  y: number;
  scale?: number;
  enterFrom?: "left" | "right" | "bottom" | "pop" | "none";
  exitTo?: "left" | "right" | "bottom" | "none";
  facing?: "left" | "right";
  tiltDeg?: number;
  floatAmp?: number;
  speaking?: boolean;
  accessories?: PopcatAccessory[];
  action?: string;
  pawPose?: PopcatPawPose;
  actionPose?: PopcatActionPose;
  badgeText?: string;
  badgeSubtext?: string;
  badgeColor?: string;
}

export interface TimelinePropCue {
  id: string;
  type?: string;
  label?: string;
  sublabel?: string;
  x: number;
  y: number;
  enterAnimation?: "pop" | "slide-up" | "slide-left" | "slide-right" | "drop";
  color?: string;
  description?: string;
}

export interface TimelineDiagramCue {
  type?: string;
  active?: boolean;
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  description?: string;
}

export interface StageTimelineCue {
  cueIndex: number;
  startPhraseIndex: number;
  endPhraseIndex: number;
  startOffset?: number;
  endOffset?: number;
  startFrame: number;
  endFrame: number;
  localStartFrame: number;
  localEndFrame: number;
  durationInFrames: number;
  activeSpeakerIds?: string[];
  stageMood?: string;
  actors?: TimelineActorCue[];
  propsAndCallouts?: TimelinePropCue[];
  diagramModule?: TimelineDiagramCue | null;
  transitionNote?: string;
}

export interface InterpolatedActorState {
  visible: boolean;
  actorId: string;
  name: string;
  x: number;
  y: number;
  scale: number;
  opacity: number;
  tiltDeg: number;
  floatAmp: number;
  flipX: boolean;
  speaking: boolean;
  isOpen: boolean;
  accessories: PopcatAccessory[];
  action: string;
  pawPose?: PopcatPawPose;
  actionPose?: PopcatActionPose;
  badgeText?: string;
  badgeSubtext?: string;
  badgeColor?: string;
}

const TRANSITION_FRAMES = 14;

/**
 * Computes the character-vs-visual choreography state for any beat:
 * - Outside [visStartFrame, visEndFrame], Popcat owns the full center stage (visualPresence = 0).
 * - Inside [visStartFrame, visEndFrame], Popcat ducks below while the diagram takes the stage (visualPresence = 1).
 * - diagramFrame starts at 0 at the exact moment the diagram pops in.
 */
export function computeBeatVisualPresence(
  localFrame: number,
  durationFrames: number,
  window?: VisualWindow
): {
  visualPresence: number;
  diagramFrame: number;
  visDurationFrames: number;
} {
  const win: VisualWindow = window ?? {
    visStartFrame: Math.round(durationFrames * 0.38),
    visEndFrame: Math.round(durationFrames * 0.92),
  };

  const enterProgress = interpolate(
    localFrame,
    [
      win.visStartFrame - TRANSITION_FRAMES / 2,
      win.visStartFrame + TRANSITION_FRAMES / 2,
    ],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.inOut(Easing.cubic),
    }
  );

  const exitProgress = interpolate(
    localFrame,
    [
      win.visEndFrame - TRANSITION_FRAMES / 2,
      win.visEndFrame + TRANSITION_FRAMES / 2,
    ],
    [1, 0],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.inOut(Easing.cubic),
    }
  );

  const visualPresence = Math.min(enterProgress, exitProgress);
  const diagramFrame = Math.max(0, localFrame - win.visStartFrame);
  const visDurationFrames = Math.max(60, win.visEndFrame - win.visStartFrame);

  return {
    visualPresence,
    diagramFrame,
    visDurationFrames,
  };
}

/**
 * Finds the currently active StageTimelineCue at `localFrame`.
 */
export function getActiveCue(
  timeline: StageTimelineCue[] | undefined,
  localFrame: number
): { cue: StageTimelineCue | undefined; cueIndex: number; cueLocalFrame: number } {
  if (!timeline || timeline.length === 0) {
    return { cue: undefined, cueIndex: 0, cueLocalFrame: localFrame };
  }
  for (let i = 0; i < timeline.length; i++) {
    const c = timeline[i];
    if (localFrame >= c.localStartFrame && localFrame < c.localEndFrame) {
      return {
        cue: c,
        cueIndex: i,
        cueLocalFrame: Math.max(0, localFrame - c.localStartFrame),
      };
    }
  }
  const last = timeline[timeline.length - 1];
  return {
    cue: last,
    cueIndex: timeline.length - 1,
    cueLocalFrame: Math.max(0, localFrame - last.localStartFrame),
  };
}

/**
 * Smoothly interpolates an actor's position, scale, tilt, accessories, and mouth state
 * across consecutive cues in `stageTimeline[]` at 60fps.
 */
export function interpolateActorTimeline(params: {
  timeline: StageTimelineCue[] | undefined;
  actorId: string;
  localFrame: number;
  popOpen: number[];
  actorPopOpen?: Record<string, number[]>;
  transitionFrames?: number;
}): InterpolatedActorState {
  const {
    timeline,
    actorId,
    localFrame,
    popOpen,
    actorPopOpen,
    transitionFrames = 14,
  } = params;

  const popIdx = Math.min(
    Math.max(0, Math.floor(localFrame)),
    Math.max(0, popOpen.length - 1)
  );
  const actorMouthArr = actorPopOpen?.[actorId];
  const fallbackOpen = Boolean(popOpen[popIdx]);

  if (!timeline || timeline.length === 0) {
    return {
      visible: false,
      actorId,
      name: actorId.toUpperCase(),
      x: 540,
      y: 980,
      scale: 1,
      opacity: 0,
      tiltDeg: 0,
      floatAmp: 4,
      flipX: false,
      speaking: false,
      isOpen: false,
      accessories: [],
      action: "",
    };
  }

  const normId = actorId.trim().toLowerCase();
  const matchActor = (a: TimelineActorCue): boolean =>
    String(a.actorId ?? "").trim().toLowerCase() === normId;

  const { cue, cueIndex } = getActiveCue(timeline, localFrame);
  const currentActor = cue?.actors?.find(matchActor);

  if (!currentActor || !cue) {
    return {
      visible: false,
      actorId,
      name: actorId.toUpperCase(),
      x: 540,
      y: 980,
      scale: 0.8,
      opacity: 0,
      tiltDeg: 0,
      floatAmp: 0,
      flipX: false,
      speaking: false,
      isOpen: false,
      accessories: [],
      action: "",
    };
  }

  const prevCue = cueIndex > 0 ? timeline[cueIndex - 1] : undefined;
  const prevActor = prevCue?.actors?.find(matchActor);

  const getX = (a: TimelineActorCue): number => a.x;
  const getY = (a: TimelineActorCue): number => a.y;
  const getScale = (a: TimelineActorCue): number => a.scale ?? 1;

  let x = getX(currentActor);
  let y = getY(currentActor);
  let scale = getScale(currentActor);
  let tiltDeg = currentActor.tiltDeg ?? 0;
  let opacity = 1;

  const framesIntoCue = Math.max(0, localFrame - cue.localStartFrame);
  const framesUntilEnd = Math.max(0, cue.localEndFrame - localFrame);

  if (prevActor && framesIntoCue <= transitionFrames) {
    const t = interpolate(framesIntoCue, [0, transitionFrames], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.inOut(Easing.cubic),
    });
    x = interpolate(t, [0, 1], [getX(prevActor), getX(currentActor)]);
    y = interpolate(t, [0, 1], [getY(prevActor), getY(currentActor)]);
    scale = interpolate(
      t,
      [0, 1],
      [getScale(prevActor), getScale(currentActor)]
    );
    tiltDeg = interpolate(
      t,
      [0, 1],
      [prevActor.tiltDeg ?? 0, currentActor.tiltDeg ?? 0]
    );
  } else if (!prevActor && currentActor.enterFrom && currentActor.enterFrom !== "none") {
    const enterDur = Math.min(16, Math.max(6, cue.durationInFrames));
    if (framesIntoCue <= enterDur) {
      const t = interpolate(framesIntoCue, [0, enterDur], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.out(Easing.back(1.25)),
      });
      if (currentActor.enterFrom === "left") {
        x = interpolate(t, [0, 1], [-220, getX(currentActor)]);
      } else if (currentActor.enterFrom === "right") {
        x = interpolate(t, [0, 1], [1300, getX(currentActor)]);
      } else if (currentActor.enterFrom === "bottom") {
        y = interpolate(t, [0, 1], [1720, getY(currentActor)]);
      } else if (currentActor.enterFrom === "pop") {
        scale = interpolate(t, [0, 1], [0.2, getScale(currentActor)]);
        opacity = interpolate(framesIntoCue, [0, 8], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
      }
    }
  }

  const nextCue = cueIndex < timeline.length - 1 ? timeline[cueIndex + 1] : undefined;
  const nextActor = nextCue?.actors?.find(matchActor);
  if (!nextActor && currentActor.exitTo && currentActor.exitTo !== "none") {
    const exitDur = Math.min(14, Math.max(6, cue.durationInFrames));
    if (framesUntilEnd <= exitDur) {
      const t = interpolate(framesUntilEnd, [exitDur, 0], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.in(Easing.cubic),
      });
      if (currentActor.exitTo === "left") {
        x = interpolate(t, [0, 1], [getX(currentActor), -240]);
      } else if (currentActor.exitTo === "right") {
        x = interpolate(t, [0, 1], [getX(currentActor), 1320]);
      } else if (currentActor.exitTo === "bottom") {
        y = interpolate(t, [0, 1], [getY(currentActor), 1740]);
      }
    }
  }

  const speaking = Boolean(currentActor.speaking);
  const resolvedMouthArr = actorPopOpen?.[normId] ?? actorMouthArr;
  const isOpen = resolvedMouthArr
    ? Boolean(resolvedMouthArr[popIdx])
    : speaking && fallbackOpen;

  return {
    visible: true,
    actorId,
    name: currentActor.name ?? actorId.toUpperCase(),
    x,
    y,
    scale,
    opacity,
    tiltDeg,
    floatAmp: currentActor.floatAmp ?? 4,
    flipX: currentActor.facing === "left",
    speaking,
    isOpen,
    accessories: currentActor.accessories ?? [],
    action: currentActor.action ?? "",
    pawPose: currentActor.pawPose,
    actionPose: currentActor.actionPose,
    badgeText: currentActor.badgeText ?? currentActor.name,
    badgeSubtext: currentActor.badgeSubtext,
    badgeColor: currentActor.badgeColor,
  };
}

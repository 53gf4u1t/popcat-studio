import React from "react";
import { Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { THEME } from "../theme";

export type PopcatAccessory =
  | "none"
  | "hardhat"
  | "visor"
  | "blindfold"
  | "goggles"
  | "crown"
  | "glasses"
  | "sweat";

export type PopcatPropSlot =
  | "none"
  | "hold_front"
  | "hold_overhead"
  | "point_forward"
  | "reach_down"
  | "throw_windup"
  | "throw_release"
  | "eat_to_mouth"
  | "shock";

/** Alias kept for type compatibility */
export type PopcatPawPose = PopcatPropSlot;

export type PopcatActionPose =
  | "idle"
  | "walk"
  | "sprint"
  | "jump"
  | "celebrate"
  | "hold_proud"
  | "hold_overhead"
  | "point"
  | "throw"
  | "pickup"
  | "eat"
  | "shiver"
  | "slump";

export interface PopcatSockets {
  /** Center of the Popcat sprite box in stage coordinates */
  center: { x: number; y: number };
  /** Front prop anchor in stage coordinates (accounts for flipX) */
  frontPaw: { x: number; y: number };
  /** Back prop anchor in stage coordinates (accounts for flipX) */
  backPaw: { x: number; y: number };
  /** Overhead prop anchor in stage coordinates */
  overhead: { x: number; y: number };
  /** Center of the open O-mouth in stage coordinates (accounts for flipX) */
  mouth: { x: number; y: number };
}

/**
 * Computes exact pixel coordinates in stage space for a Popcat placed with center at (centerX, centerY),
 * so props can be positioned, thrown between cats, picked up, or eaten into the open mouth.
 */
export function getPopcatSockets(params: {
  /** Stage X of the Popcat's horizontal center */
  centerX: number;
  /** Stage Y of the Popcat's sprite vertical center */
  centerY: number;
  size?: number;
  flipX?: boolean;
}): PopcatSockets {
  const { centerX, centerY, size = 340, flipX = false } = params;
  const dir = flipX ? -1 : 1;
  const scale = size / 200;

  return {
    center: { x: centerX, y: centerY },
    frontPaw: {
      x: Math.round(centerX + dir * 68 * scale),
      y: Math.round(centerY + 14 * scale),
    },
    backPaw: {
      x: Math.round(centerX - dir * 56 * scale),
      y: Math.round(centerY + 18 * scale),
    },
    overhead: {
      x: Math.round(centerX + dir * 2 * scale),
      y: Math.round(centerY - 88 * scale),
    },
    mouth: {
      x: Math.round(centerX + dir * 20 * scale),
      y: Math.round(centerY + 10 * scale),
    },
  };
}

export interface PopcatActorProps {
  isOpen: boolean;
  size?: number;
  flipX?: boolean;
  /** Single accessory (backward-compatible) */
  accessory?: PopcatAccessory;
  /** Multiple non-conflicting accessories (e.g. ["crown", "glasses", "sweat"]) */
  accessories?: PopcatAccessory[];
  /** Prop placement & comic action slot (no stick arms/paws — uses pure body kinematics & prop positioning) */
  pawPose?: PopcatPropSlot;
  /** Whole-body procedural motion preset */
  actionPose?: PopcatActionPose;
  /** Prop mounted directly to the Popcat's active prop socket (moves/tilts with the cat; text is never mirrored when flipX=true) */
  heldProp?: React.ReactNode;
  /** Optional pixel/rotation offset `{ x, y, rotateDeg }` for fine-tuning the heldProp attachment */
  heldPropOffset?: { x?: number; y?: number; rotateDeg?: number };
  /** Extra body tilt angle in degrees */
  tiltDeg?: number;
  /** Gentle idle bobbing amplitude in pixels (default 0) */
  floatAmp?: number;
  badgeText?: string;
  badgeSubtext?: string;
  badgeColor?: string;
  badgeTextColor?: string;
  showPopLines?: boolean;
  style?: React.CSSProperties;
}

export const PopcatActor: React.FC<PopcatActorProps> = ({
  isOpen,
  size = 340,
  flipX = false,
  accessory = "none",
  accessories,
  pawPose,
  actionPose = "idle",
  heldProp,
  heldPropOffset,
  tiltDeg = 0,
  floatAmp = 0,
  badgeText,
  badgeSubtext,
  badgeColor = THEME.bgCard,
  badgeTextColor = THEME.ink,
  showPopLines = true,
  style,
}) => {
  const frame = useCurrentFrame();

  const activeAccessories = new Set<PopcatAccessory>();
  if (accessory && accessory !== "none") {
    activeAccessories.add(accessory);
  }
  if (accessories) {
    for (const acc of accessories) {
      if (acc && acc !== "none") {
        activeAccessories.add(acc);
      }
    }
  }

  // Resolve prop slot from pawPose / actionPose / heldProp
  const resolvedSlot: PopcatPropSlot =
    pawPose ??
    (actionPose === "hold_overhead"
      ? "hold_overhead"
      : actionPose === "point"
        ? "point_forward"
        : actionPose === "pickup"
          ? "reach_down"
          : actionPose === "throw"
            ? "throw_release"
            : actionPose === "eat"
              ? "eat_to_mouth"
              : actionPose === "shiver"
                ? "shock"
                : heldProp
                  ? "hold_front"
                  : "none");

  const dir = flipX ? -1 : 1;

  // Expressive whole-body kinematics (rotation, lunge, squash-and-stretch, bounce)
  let poseTranslateX = 0;
  let poseTranslateY = floatAmp > 0 ? Math.sin(frame * 0.12) * floatAmp : 0;
  let poseRotateDeg = tiltDeg;
  let poseScaleX = 1;
  let poseScaleY = 1;

  if (actionPose === "walk") {
    poseTranslateY += -Math.abs(Math.sin(frame * 0.28)) * (size * 0.045);
    poseRotateDeg += Math.sin(frame * 0.28) * 5;
  } else if (actionPose === "sprint") {
    poseTranslateY += -Math.abs(Math.sin(frame * 0.48)) * (size * 0.07);
    poseRotateDeg += dir * 10 + Math.sin(frame * 0.48) * 6;
  } else if (actionPose === "jump" || actionPose === "celebrate") {
    const hop = Math.abs(Math.sin(frame * 0.26));
    poseTranslateY += -hop * (size * 0.12);
    poseScaleY = 0.94 + hop * 0.1;
    poseScaleX = 1.04 - hop * 0.06;
  } else if (actionPose === "shiver" || resolvedSlot === "shock") {
    poseTranslateX += Math.sin(frame * 1.7) * 4;
    poseRotateDeg += Math.cos(frame * 1.4) * 3.5;
    poseScaleY = 1.03;
    poseScaleX = 0.97;
  } else if (actionPose === "slump") {
    poseTranslateY += size * 0.04;
    poseScaleY = 0.91;
    poseScaleX = 1.06;
    poseRotateDeg += dir * -6;
  } else if (actionPose === "eat" || resolvedSlot === "eat_to_mouth") {
    const chompPulse = Math.sin(frame * 0.75);
    poseTranslateX += dir * 6;
    poseTranslateY += chompPulse * 4;
    poseRotateDeg += dir * 6 + chompPulse * 3;
  } else if (resolvedSlot === "hold_overhead") {
    poseScaleY = 1.04;
    poseScaleX = 0.97;
    poseRotateDeg += dir * -3;
  } else if (resolvedSlot === "throw_windup") {
    poseTranslateX += dir * -12;
    poseRotateDeg += dir * -14;
    poseScaleX = 0.95;
    poseScaleY = 1.04;
  } else if (resolvedSlot === "throw_release") {
    poseTranslateX += dir * 14;
    poseRotateDeg += dir * 12;
    poseScaleX = 1.04;
    poseScaleY = 0.96;
  } else if (resolvedSlot === "reach_down") {
    poseTranslateY += size * 0.03;
    poseRotateDeg += dir * 14;
  }

  // Force rapid jaw chomp when eating
  const effectiveOpen =
    actionPose === "eat" ? Math.floor(frame / 4) % 2 === 0 || isOpen : isOpen;

  // Compute where heldProp sits in unflipped coordinates so it moves/tilts with Popcat
  // while keeping all text inside heldProp right-side-up even when flipX=true.
  const scale = size / 200;
  let propAnchorX = size / 2 + dir * 72 * scale;
  let propAnchorY = size / 2 + 12 * scale;
  let propBaseRotate = dir * -5;

  if (resolvedSlot === "hold_overhead") {
    propAnchorX = size / 2 + dir * 2 * scale;
    propAnchorY = size / 2 - 86 * scale;
    propBaseRotate = dir * -3;
  } else if (resolvedSlot === "reach_down") {
    propAnchorX = size / 2 + dir * 64 * scale;
    propAnchorY = size / 2 + 54 * scale;
    propBaseRotate = dir * 14;
  } else if (resolvedSlot === "eat_to_mouth") {
    propAnchorX = size / 2 + dir * 22 * scale;
    propAnchorY = size / 2 + 10 * scale;
    propBaseRotate = dir * -12;
  } else if (resolvedSlot === "throw_windup") {
    propAnchorX = size / 2 - dir * 58 * scale;
    propAnchorY = size / 2 + 12 * scale;
    propBaseRotate = dir * -24;
  }

  propAnchorX += heldPropOffset?.x ?? 0;
  propAnchorY += heldPropOffset?.y ?? 0;
  const finalPropRotate = propBaseRotate + (heldPropOffset?.rotateDeg ?? 0);

  return (
    <div
      style={{
        position: "relative",
        width: size,
        height: badgeText ? size + 54 : size,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "flex-start",
        userSelect: "none",
        ...style,
      }}
    >
      {/* Ground shadow */}
      <div
        style={{
          position: "absolute",
          top: size * 0.74,
          width: size * 0.56,
          height: size * 0.09,
          borderRadius: "50%",
          backgroundColor: "rgba(58, 27, 25, 0.14)",
          transform: `scale(${interpolate(poseTranslateY, [-40, 0], [0.75, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          })})`,
        }}
      />

      {/* Outer kinematic body rig (unflipped so heldProp text stays right-side-up) */}
      <div
        style={{
          position: "relative",
          width: size,
          height: size,
          transform: `translate(${poseTranslateX}px, ${poseTranslateY + (effectiveOpen ? -6 : 0)}px) rotate(${poseRotateDeg}deg) scale(${poseScaleX * (effectiveOpen ? 1.02 : 1)}, ${poseScaleY * (effectiveOpen ? 1.02 : 1)})`,
        }}
      >
        {/* Layer 1: Popcat sprite + head accessories + comic action lines (flipped when flipX=true) */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            transform: flipX ? "scaleX(-1)" : undefined,
            zIndex: 2,
          }}
        >
          <Img
            src={staticFile("popcat_closed.png")}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "contain",
              opacity: effectiveOpen ? 0 : 1,
            }}
          />
          <Img
            src={staticFile("popcat_open.png")}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "contain",
              opacity: effectiveOpen ? 1 : 0,
            }}
          />

          {/*
            Landmarks in 200x200 viewBox:
            - Crown between ears: x = 80..122, y = 60..62
            - Left eye center: (92, 74)
            - Right eye center: (128, 73.5)
            - Open O-mouth center: (118, 112)
          */}
          <svg
            viewBox="0 0 200 200"
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              overflow: "visible",
            }}
          >
            {effectiveOpen && showPopLines && (
              <g stroke={THEME.red} strokeWidth="4.5" strokeLinecap="round">
                <line x1="158" y1="84" x2="175" y2="74" />
                <line x1="163" y1="103" x2="182" y2="101" />
                <line x1="158" y1="122" x2="175" y2="130" />
              </g>
            )}

            {activeAccessories.has("hardhat") && (
              <g>
                <path
                  d="M 78 61 C 80 35, 122 35, 124 61 Z"
                  fill="#F4A62A"
                  stroke={THEME.ink}
                  strokeWidth="4"
                  strokeLinejoin="round"
                />
                <path
                  d="M 96 37 L 107 37 L 109 59 L 94 59 Z"
                  fill="#FFD166"
                  stroke={THEME.ink}
                  strokeWidth="3.2"
                />
                <path
                  d="M 72 61 L 132 61"
                  stroke={THEME.ink}
                  strokeWidth="5.5"
                  strokeLinecap="round"
                />
              </g>
            )}

            {activeAccessories.has("visor") && (
              <g>
                <path
                  d="M 78 62 Q 102 58 125 61 L 125 66 Q 102 63 78 67 Z"
                  fill="#FAF3F0"
                  stroke={THEME.ink}
                  strokeWidth="3.2"
                  strokeLinejoin="round"
                />
                <path
                  d="M 78 65 Q 108 61 139 65 Q 142 70 132 71 Q 105 68 80 70 Z"
                  fill="rgba(217, 65, 58, 0.88)"
                  stroke={THEME.ink}
                  strokeWidth="3.2"
                  strokeLinejoin="round"
                />
              </g>
            )}

            {activeAccessories.has("blindfold") && (
              <g>
                <rect
                  x="73"
                  y="64"
                  width="68"
                  height="20"
                  rx="7"
                  transform="rotate(-1.5 107 74)"
                  fill={THEME.ink}
                  stroke="#FAF3F0"
                  strokeWidth="3"
                />
                <line
                  x1="82"
                  y1="74"
                  x2="132"
                  y2="72.5"
                  stroke={THEME.red}
                  strokeWidth="3.2"
                  strokeLinecap="round"
                />
              </g>
            )}

            {activeAccessories.has("goggles") && (
              <g>
                <line
                  x1="64"
                  y1="70"
                  x2="79"
                  y2="73"
                  stroke={THEME.ink}
                  strokeWidth="4"
                  strokeLinecap="round"
                />
                <circle
                  cx="92"
                  cy="74"
                  r="13"
                  fill="rgba(31, 122, 82, 0.36)"
                  stroke={THEME.ink}
                  strokeWidth="4"
                />
                <circle
                  cx="128"
                  cy="73.5"
                  r="12"
                  fill="rgba(31, 122, 82, 0.36)"
                  stroke={THEME.ink}
                  strokeWidth="4"
                />
                <line
                  x1="105"
                  y1="74"
                  x2="116"
                  y2="73.5"
                  stroke={THEME.ink}
                  strokeWidth="4"
                />
              </g>
            )}

            {activeAccessories.has("glasses") && (
              <g>
                <line
                  x1="64"
                  y1="70"
                  x2="76"
                  y2="72"
                  stroke={THEME.ink}
                  strokeWidth="3.8"
                  strokeLinecap="round"
                />
                <rect
                  x="76"
                  y="65"
                  width="31"
                  height="18"
                  rx="5"
                  fill="rgba(255,255,255,0.28)"
                  stroke={THEME.ink}
                  strokeWidth="3.8"
                />
                <rect
                  x="114"
                  y="64.5"
                  width="27"
                  height="18"
                  rx="5"
                  fill="rgba(255,255,255,0.28)"
                  stroke={THEME.ink}
                  strokeWidth="3.8"
                />
                <line
                  x1="107"
                  y1="73"
                  x2="114"
                  y2="72.5"
                  stroke={THEME.ink}
                  strokeWidth="3.8"
                />
              </g>
            )}

            {activeAccessories.has("crown") && (
              <g>
                <path
                  d="M 80 61 L 77 38 L 93 49 L 102 32 L 112 49 L 125 38 L 122 61 Z"
                  fill="#F5B82E"
                  stroke={THEME.ink}
                  strokeWidth="3.8"
                  strokeLinejoin="round"
                />
              </g>
            )}

            {activeAccessories.has("sweat") && (
              <g>
                <path
                  d="M 48 64 C 42 76, 44 86, 50 86 C 56 86, 58 76, 48 64 Z"
                  fill="#5AB1E6"
                  stroke={THEME.ink}
                  strokeWidth="3"
                />
                <path
                  d="M 36 86 C 31 96, 33 104, 38 104 C 43 104, 45 96, 36 86 Z"
                  fill="#5AB1E6"
                  stroke={THEME.ink}
                  strokeWidth="3"
                />
              </g>
            )}

            {/* Subtle comic motion accents (no stick paws!) */}
            {resolvedSlot === "throw_release" && (
              <g stroke={THEME.inkSoft} strokeWidth="4" strokeLinecap="round">
                <line x1="42" y1="92" x2="16" y2="98" />
                <line x1="38" y1="114" x2="10" y2="120" />
                <line x1="44" y1="136" x2="20" y2="142" />
              </g>
            )}

            {resolvedSlot === "hold_overhead" && (
              <g stroke={THEME.gold} strokeWidth="4" strokeLinecap="round">
                <line x1="58" y1="22" x2="44" y2="10" />
                <line x1="146" y1="22" x2="160" y2="10" />
              </g>
            )}

            {resolvedSlot === "eat_to_mouth" && (
              <g>
                {/* Comic crumbs & chomp bursts around open mouth */}
                <circle cx="152" cy="92" r="3.6" fill={THEME.amber} stroke={THEME.ink} strokeWidth="2" />
                <circle cx="162" cy="110" r="3" fill={THEME.gold} stroke={THEME.ink} strokeWidth="2" />
                <circle cx="150" cy="132" r="3.4" fill={THEME.amber} stroke={THEME.ink} strokeWidth="2" />
              </g>
            )}

            {resolvedSlot === "shock" && (
              <g stroke={THEME.red} strokeWidth="4.5" strokeLinecap="round">
                {/* Comic panic vibration lines framing the head */}
                <path d="M 50 48 L 38 36 M 44 60 L 28 56" />
                <path d="M 150 48 L 162 36 M 156 60 L 172 56" />
              </g>
            )}
          </svg>
        </div>

        {/* Layer 2: Held prop (moves & tilts with Popcat's body; never mirrors text when flipX=true) */}
        {heldProp && (
          <div
            style={{
              position: "absolute",
              left: propAnchorX,
              top: propAnchorY,
              transform: `translate(-50%, -50%) rotate(${finalPropRotate}deg)`,
              zIndex: 4,
              pointerEvents: "none",
            }}
          >
            {heldProp}
          </div>
        )}
      </div>

      {badgeText && (
        <div
          style={{
            marginTop: -size * 0.15,
            padding: "8px 22px",
            borderRadius: 999,
            backgroundColor: badgeColor,
            border: `3.5px solid ${THEME.ink}`,
            boxShadow: `0 5px 0 ${THEME.ink}`,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            zIndex: 5,
          }}
        >
          <span
            style={{
              fontFamily: THEME.fontMono,
              fontSize: 20,
              fontWeight: 900,
              letterSpacing: "0.03em",
              color: badgeTextColor,
              whiteSpace: "nowrap",
            }}
          >
            {badgeText}
          </span>
          {badgeSubtext && (
            <span
              style={{
                fontFamily: THEME.fontSans,
                fontSize: 15,
                fontWeight: 800,
                color: badgeTextColor,
                opacity: 0.88,
                whiteSpace: "nowrap",
              }}
            >
              {badgeSubtext}
            </span>
          )}
        </div>
      )}
    </div>
  );
};

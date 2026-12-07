import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { THEME } from "../theme";
import { PopcatActor } from "./PopcatActor";
import { SfxCue } from "./StagePrimitives";

export interface LikeSubscribeOutroProps {
  /** Duration of the outro in frames (default 150 frames = 2.5s @ 60fps) */
  durationFrames?: number;
  /** Whether to play Bob's signature Popcat mouth-pops + tactile button clicks (default true) */
  enableSfx?: boolean;
}

/**
 * Templated end card appended automatically by Step 07 (`render_final.py`).
 * Zero spoken voiceover — features Bob's iconic Popcat mouth-pop sounds synced 1:1
 * to his celebratory mouth pops + crisp button clicks over the gently fading BGM bed.
 */
export const LikeSubscribeOutro: React.FC<LikeSubscribeOutroProps> = ({
  durationFrames = 150,
  enableSfx = true,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Smooth entrance & exit envelope
  const enterSpring = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 180, mass: 0.75 },
  });

  const pillSpring = spring({
    frame: Math.max(0, frame - 4),
    fps,
    config: { damping: 14, stiffness: 190, mass: 0.7 },
  });

  const cardSpring = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 13, stiffness: 170, mass: 0.8 },
  });

  const bobSpring = spring({
    frame: Math.max(0, frame - 12),
    fps,
    config: { damping: 12, stiffness: 165, mass: 0.85 },
  });

  // Tactile click #1: LIKE button at frame 34
  const likeClickFrame = 34;
  const isLiked = frame >= likeClickFrame;
  const likePress =
    frame >= likeClickFrame - 3 && frame < likeClickFrame + 5
      ? interpolate(
          frame,
          [likeClickFrame - 3, likeClickFrame, likeClickFrame + 5],
          [0, 1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        )
      : 0;
  const likeBurst = spring({
    frame: Math.max(0, frame - likeClickFrame),
    fps,
    config: { damping: 11, stiffness: 210, mass: 0.6 },
  });

  // Tactile click #2: SUBSCRIBE button at frame 62
  const subClickFrame = 62;
  const isSubscribed = frame >= subClickFrame;
  const subPress =
    frame >= subClickFrame - 3 && frame < subClickFrame + 5
      ? interpolate(
          frame,
          [subClickFrame - 3, subClickFrame, subClickFrame + 5],
          [0, 1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        )
      : 0;
  const subBurst = spring({
    frame: Math.max(0, frame - subClickFrame),
    fps,
    config: { damping: 11, stiffness: 210, mass: 0.6 },
  });

  // Bell ring wiggle right after subscribe click
  const bellWiggle =
    frame >= subClickFrame && frame <= subClickFrame + 32
      ? Math.sin((frame - subClickFrame) * 0.85) *
        interpolate(frame, [subClickFrame, subClickFrame + 32], [18, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 0;

  // Bob's silent celebratory mouth pop rhythm synced to the two button clicks
  const bobMouthOpen =
    (frame >= likeClickFrame && frame <= likeClickFrame + 16) ||
    (frame >= subClickFrame && frame <= subClickFrame + 18) ||
    (frame >= 96 && frame <= 110) ||
    (frame >= 120 && frame <= 134);

  const likeTranslateY = Math.round(likePress * 7);
  const likeShadowY = Math.max(2, 9 - likeTranslateY);

  const subTranslateY = Math.round(subPress * 7);
  const subShadowY = Math.max(2, 9 - subTranslateY);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: THEME.bgCanvas,
        backgroundImage: `radial-gradient(${THEME.shadow} 2px, transparent 2px)`,
        backgroundSize: "36px 36px",
        overflow: "hidden",
        opacity: interpolate(enterSpring, [0, 1], [0, 1]),
      }}
    >
      {/* Signature Popcat mouth-pops & tactile button clicks (zero spoken voiceover) */}
      {enableSfx && (
        <>
          <SfxCue sound="mouseClick" frame={likeClickFrame - 1} />
          <SfxCue sound="popcat" frame={likeClickFrame} playbackRate={1.0} />
          <SfxCue sound="switch" frame={subClickFrame - 1} />
          <SfxCue sound="popcat" frame={subClickFrame} playbackRate={1.06} />
          <SfxCue sound="ding" frame={subClickFrame + 2} volume={0.22} />
          <SfxCue sound="popcat" frame={96} playbackRate={0.97} />
          <SfxCue sound="popcat" frame={120} playbackRate={1.09} />
        </>
      )}

      {/* Subtle warm radial spotlight behind hero card */}
      <div
        style={{
          position: "absolute",
          left: 540 - 460,
          top: 220,
          width: 920,
          height: 920,
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(250,243,240,0.75) 0%, rgba(238,223,220,0) 70%)",
          pointerEvents: "none",
        }}
      />

      {/* 1. Top Channel Pill */}
      <div
        style={{
          position: "absolute",
          top: 195,
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
          transform: `translateY(${interpolate(pillSpring, [0, 1], [-36, 0])}px) scale(${interpolate(
            pillSpring,
            [0, 1],
            [0.88, 1]
          )})`,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 14,
            padding: "14px 32px",
            borderRadius: 999,
            backgroundColor: THEME.bgCard,
            border: `4px solid ${THEME.ink}`,
            boxShadow: `0 7px 0 ${THEME.ink}`,
          }}
        >
          <span
            style={{
              display: "inline-block",
              width: 16,
              height: 16,
              borderRadius: "50%",
              backgroundColor: THEME.gold,
              border: `3px solid ${THEME.ink}`,
            }}
          />
          <span
            style={{
              fontFamily: THEME.fontMono,
              fontSize: 23,
              fontWeight: 900,
              letterSpacing: "0.06em",
              color: THEME.ink,
            }}
          >
            BOB THE POPCAT • @bobthepopcat101
          </span>
        </div>
      </div>

      {/* 2. Center Hero CTA Card */}
      <div
        style={{
          position: "absolute",
          top: 315,
          left: 76,
          width: 928,
          borderRadius: 42,
          backgroundColor: THEME.bgCard,
          border: `5px solid ${THEME.ink}`,
          boxShadow: `0 14px 0 ${THEME.ink}`,
          padding: "52px 48px 56px 48px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          transform: `translateY(${interpolate(cardSpring, [0, 1], [48, 0])}px) scale(${interpolate(
            cardSpring,
            [0, 1],
            [0.92, 1]
          )})`,
        }}
      >
        {/* Eyebrow Pill */}
        <div
          style={{
            padding: "8px 22px",
            borderRadius: 999,
            backgroundColor: THEME.goldSoft,
            border: `3px solid ${THEME.ink}`,
            fontFamily: THEME.fontMono,
            fontSize: 21,
            fontWeight: 900,
            letterSpacing: "0.08em",
            color: THEME.ink,
            marginBottom: 22,
          }}
        >
          ENJOYED THIS STORY?
        </div>

        {/* Main Display Headline */}
        <div
          style={{
            fontFamily: THEME.fontSans,
            fontSize: 68,
            fontWeight: 900,
            lineHeight: 1.04,
            letterSpacing: "-0.03em",
            color: THEME.ink,
            marginBottom: 18,
          }}
        >
          LIKE & SUBSCRIBE
        </div>

        {/* Clean 2-Line Value Proposition */}
        <div
          style={{
            fontFamily: THEME.fontSans,
            fontSize: 28,
            fontWeight: 700,
            lineHeight: 1.36,
            color: THEME.inkSoft,
            maxWidth: 760,
            marginBottom: 42,
          }}
        >
          More animated stories on bizarre loopholes, broken math, and hidden
          financial glitches.
        </div>

        {/* Tactile Button Row */}
        <div
          style={{
            display: "flex",
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "center",
            gap: 28,
            width: "100%",
          }}
        >
          {/* LIKE BUTTON */}
          <div style={{ position: "relative" }}>
            {/* Comic burst rays on click */}
            {isLiked && (
              <svg
                viewBox="0 0 380 150"
                style={{
                  position: "absolute",
                  left: -20,
                  top: -22,
                  width: 380,
                  height: 150,
                  overflow: "visible",
                  pointerEvents: "none",
                  opacity: interpolate(
                    frame,
                    [likeClickFrame, likeClickFrame + 8, likeClickFrame + 28],
                    [0, 1, 0],
                    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                  ),
                }}
              >
                <g stroke={THEME.gold} strokeWidth="5" strokeLinecap="round">
                  <line x1="34" y1="20" x2="14" y2="4" />
                  <line x1="190" y1="10" x2="190" y2="-10" />
                  <line x1="346" y1="20" x2="366" y2="4" />
                </g>
              </svg>
            )}

            <div
              style={{
                minWidth: 340,
                height: 108,
                padding: "0 34px",
                borderRadius: 26,
                backgroundColor: isLiked ? THEME.gold : THEME.bgCardAlt,
                border: `4.5px solid ${THEME.ink}`,
                boxShadow: `0 ${likeShadowY}px 0 ${THEME.ink}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: 18,
                transform: `translateY(${likeTranslateY}px) scale(${
                  isLiked
                    ? interpolate(likeBurst, [0, 0.5, 1], [0.96, 1.05, 1])
                    : 1
                })`,
              }}
            >
              {/* Crisp Thumbs-Up SVG */}
              <svg
                width="42"
                height="42"
                viewBox="0 0 44 44"
                style={{
                  transform: isLiked ? "rotate(-8deg) scale(1.08)" : "none",
                }}
              >
                <path
                  d="M14 20V37H7V20H14ZM18 37H32.5C34.8 37 36.7 35.4 37.2 33.1L39.8 21.1C40.4 18.2 38.2 15.5 35.2 15.5H26.5L28.1 8.4C28.5 6.6 27.5 4.8 25.8 4.2C24.4 3.7 22.8 4.3 22 5.6L18 14V37Z"
                  fill={isLiked ? THEME.bgCard : THEME.goldSoft}
                  stroke={THEME.ink}
                  strokeWidth="3.5"
                  strokeLinejoin="round"
                />
              </svg>
              <span
                style={{
                  fontFamily: THEME.fontMono,
                  fontSize: 32,
                  fontWeight: 900,
                  letterSpacing: "0.04em",
                  color: THEME.ink,
                }}
              >
                LIKE
              </span>
            </div>
          </div>

          {/* SUBSCRIBE BUTTON */}
          <div style={{ position: "relative" }}>
            {/* Comic burst rays on click */}
            {isSubscribed && (
              <svg
                viewBox="0 0 440 150"
                style={{
                  position: "absolute",
                  left: -20,
                  top: -22,
                  width: 440,
                  height: 150,
                  overflow: "visible",
                  pointerEvents: "none",
                  opacity: interpolate(
                    frame,
                    [subClickFrame, subClickFrame + 8, subClickFrame + 30],
                    [0, 1, 0],
                    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
                  ),
                }}
              >
                <g stroke={THEME.red} strokeWidth="5" strokeLinecap="round">
                  <line x1="36" y1="20" x2="14" y2="2" />
                  <line x1="220" y1="10" x2="220" y2="-12" />
                  <line x1="404" y1="20" x2="426" y2="2" />
                </g>
              </svg>
            )}

            <div
              style={{
                minWidth: 420,
                height: 108,
                padding: "0 36px",
                borderRadius: 26,
                backgroundColor: THEME.red,
                border: `4.5px solid ${THEME.ink}`,
                boxShadow: `0 ${subShadowY}px 0 ${THEME.ink}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: 18,
                transform: `translateY(${subTranslateY}px) scale(${
                  isSubscribed
                    ? interpolate(subBurst, [0, 0.5, 1], [0.96, 1.06, 1])
                    : 1
                })`,
              }}
            >
              {/* Notification Bell SVG */}
              <svg
                width="42"
                height="42"
                viewBox="0 0 44 44"
                style={{
                  transform: `rotate(${bellWiggle}deg)`,
                  transformOrigin: "22px 6px",
                }}
              >
                <path
                  d="M22 6C15.4 6 10 11.4 10 18V27L6 31V33H38V31L34 27V18C34 11.4 28.6 6 22 6Z"
                  fill={ isSubscribed ? THEME.gold : "#FAF3F0" }
                  stroke={THEME.ink}
                  strokeWidth="3.5"
                  strokeLinejoin="round"
                />
                <path
                  d="M17.5 34C18.1 36.8 19.9 38.5 22 38.5C24.1 38.5 25.9 36.8 26.5 34H17.5Z"
                  fill={THEME.gold}
                  stroke={THEME.ink}
                  strokeWidth="3"
                />
              </svg>
              <span
                style={{
                  fontFamily: THEME.fontMono,
                  fontSize: 32,
                  fontWeight: 900,
                  letterSpacing: "0.04em",
                  color: "#FAF3F0",
                }}
              >
                SUBSCRIBE
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* 3. Bottom Stage — Bob the Popcat Celebrating */}
      <div
        style={{
          position: "absolute",
          left: 540 - 230,
          top: 955,
          transform: `translateY(${interpolate(bobSpring, [0, 1], [90, 0])}px) scale(${interpolate(
            bobSpring,
            [0, 1],
            [0.85, 1]
          )})`,
        }}
      >
        <PopcatActor
          isOpen={bobMouthOpen}
          size={460}
          accessory="crown"
          actionPose="celebrate"
          pawPose="hold_front"
          badgeText="BOB THE POPCAT"
          badgeSubtext="SEE YOU NEXT EPISODE"
          badgeColor={THEME.gold}
          badgeTextColor={THEME.ink}
          heldPropOffset={{ x: 64, y: -24, rotateDeg: 6 }}
          heldProp={
            <div
              style={{
                padding: "12px 22px",
                borderRadius: 20,
                backgroundColor: THEME.bgCard,
                border: `4px solid ${THEME.ink}`,
                boxShadow: `0 6px 0 ${THEME.ink}`,
                display: "flex",
                alignItems: "center",
                gap: 10,
              }}
            >
              <svg width="30" height="30" viewBox="0 0 32 32">
                <path
                  d="M16 28C16 28 3.5 20.2 3.5 11.2C3.5 6.8 6.9 3.5 11 3.5C13.5 3.5 15.2 4.8 16 6.4C16.8 4.8 18.5 3.5 21 3.5C25.1 3.5 28.5 6.8 28.5 11.2C28.5 20.2 16 28 16 28Z"
                  fill={THEME.red}
                  stroke={THEME.ink}
                  strokeWidth="3"
                  strokeLinejoin="round"
                />
              </svg>
              <span
                style={{
                  fontFamily: THEME.fontMono,
                  fontSize: 22,
                  fontWeight: 900,
                  color: THEME.ink,
                  whiteSpace: "nowrap",
                }}
              >
                +1 SUB
              </span>
            </div>
          }
        />
      </div>
    </AbsoluteFill>
  );
};

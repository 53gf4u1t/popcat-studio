import React from "react";
import { Easing, interpolate, spring, useVideoConfig } from "remotion";
import { THEME } from "../theme";

export interface TimedWord {
  word: string;
  phraseIndex: number;
  wordIndexInPhrase: number;
  startSec: number;
  endSec: number;
  startFrame: number;
  endFrame: number;
  localStartFrame?: number;
  localEndFrame?: number;
}

export interface TimedPhrase {
  phraseIndex: number;
  text: string;
  words: TimedWord[];
  startFrame: number;
  endFrame: number;
  localStartFrame?: number;
  localEndFrame?: number;
}

export type WordTiming = TimedWord;
export type PhraseTiming = TimedPhrase;

interface SmoothCaptionProps {
  phrases: TimedPhrase[];
  globalFrame: number;
}

let sharedMeasureSpan: HTMLSpanElement | null = null;

function measureWordBoxWidth(word: string, fontSize: number): number {
  const padX = 36;
  if (typeof document !== "undefined" && document.body) {
    if (!sharedMeasureSpan) {
      sharedMeasureSpan = document.createElement("span");
      sharedMeasureSpan.style.position = "fixed";
      sharedMeasureSpan.style.left = "-9999px";
      sharedMeasureSpan.style.top = "-9999px";
      sharedMeasureSpan.style.visibility = "hidden";
      sharedMeasureSpan.style.pointerEvents = "none";
      sharedMeasureSpan.style.whiteSpace = "nowrap";
      sharedMeasureSpan.style.fontFamily = THEME.fontSans;
      sharedMeasureSpan.style.fontWeight = "900";
      sharedMeasureSpan.style.letterSpacing = "-0.025em";
      sharedMeasureSpan.style.lineHeight = "1.1";
      document.body.appendChild(sharedMeasureSpan);
    }
    sharedMeasureSpan.style.fontSize = `${fontSize}px`;
    sharedMeasureSpan.textContent = word;
    const rectWidth = sharedMeasureSpan.getBoundingClientRect().width;
    if (rectWidth > 0) {
      return Math.ceil(rectWidth) + padX;
    }
  }
  return Math.ceil(word.length * fontSize * 0.62) + padX;
}

export const SmoothCaption: React.FC<SmoothCaptionProps> = ({
  phrases,
  globalFrame,
}) => {
  const { fps } = useVideoConfig();

  if (!phrases || phrases.length === 0) {
    return null;
  }

  let activePhrase = phrases[0];
  for (const p of phrases) {
    if (globalFrame >= p.startFrame && globalFrame <= p.endFrame) {
      activePhrase = p;
      break;
    }
    if (globalFrame > p.endFrame) {
      activePhrase = p;
    }
  }

  const words = activePhrase.words;
  if (!words || words.length === 0) {
    return null;
  }

  const baseFontSize = 48;
  const gap = 10;
  const rawWidths = words.map((w) => measureWordBoxWidth(w.word, baseFontSize));
  const rawTotalWidth =
    rawWidths.reduce((acc, w) => acc + w, 0) + gap * Math.max(0, words.length - 1);

  const maxAllowedWidth = 820;
  const fontScale = rawTotalWidth > maxAllowedWidth ? maxAllowedWidth / rawTotalWidth : 1;
  const fontSize = Math.round(baseFontSize * fontScale);
  const wordWidths = words.map((w) => measureWordBoxWidth(w.word, fontSize));

  const wordLefts: number[] = [];
  let cursorX = 0;
  for (let i = 0; i < words.length; i++) {
    wordLefts.push(cursorX);
    cursorX += wordWidths[i] + gap;
  }

  let continuousIndex = 0;
  for (let k = 1; k < words.length; k++) {
    const startTransition = words[k].startFrame - 3;
    const endTransition = words[k].startFrame + 4;
    const p = interpolate(
      globalFrame,
      [startTransition, endTransition],
      [0, 1],
      {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.inOut(Easing.cubic),
      }
    );
    continuousIndex += p;
  }

  const clampedIndex = Math.max(0, Math.min(words.length - 1, continuousIndex));
  const i0 = Math.floor(clampedIndex);
  const i1 = Math.min(words.length - 1, i0 + 1);
  const alpha = clampedIndex - i0;

  const left0 = wordLefts[i0];
  const left1 = wordLefts[i1];
  const width0 = wordWidths[i0];
  const width1 = wordWidths[i1];

  const liquidStretch = 14 * Math.sin(Math.PI * alpha);
  const pillWidth = width0 * (1 - alpha) + width1 * alpha + liquidStretch;
  const pillLeft = left0 * (1 - alpha) + left1 * alpha - liquidStretch * 0.5;
  const totalRowWidth = Math.max(1, cursorX - gap);
  const clipLeft = Math.max(0, pillLeft);
  const clipRight = Math.max(0, totalRowWidth - (pillLeft + pillWidth));

  const phraseEntrance = spring({
    frame: globalFrame - activePhrase.startFrame,
    fps,
    config: { damping: 20, stiffness: 260, mass: 0.5 },
  });

  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 64,
        bottom: 228,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        pointerEvents: "none",
        transform: `translateY(${(1 - phraseEntrance) * 10}px)`,
      }}
    >
      <div
        style={{
          position: "relative",
          width: totalRowWidth,
          height: fontSize + 28,
          display: "flex",
          flexDirection: "row",
          alignItems: "center",
        }}
      >
        {/* Layer 1: Dark ink words on canvas */}
        {words.map((w, idx) => (
          <span
            key={`dark-${activePhrase.phraseIndex}-${idx}-${w.word}`}
            style={{
              position: "absolute",
              left: wordLefts[idx],
              top: 0,
              bottom: 0,
              width: wordWidths[idx],
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              zIndex: 1,
              fontFamily: THEME.fontSans,
              fontSize,
              fontWeight: 900,
              letterSpacing: "-0.025em",
              lineHeight: 1.1,
              color: THEME.ink,
              textShadow: "0 2px 0 rgba(250, 243, 240, 0.9)",
              whiteSpace: "nowrap",
            }}
          >
            {w.word}
          </span>
        ))}

        {/* Layer 2: Gliding red pill */}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            bottom: 0,
            width: pillWidth,
            transform: `translateX(${pillLeft}px)`,
            backgroundColor: THEME.red,
            borderRadius: 18,
            border: `3.5px solid ${THEME.ink}`,
            boxShadow: `0 6px 0 ${THEME.ink}`,
            boxSizing: "border-box",
            zIndex: 2,
          }}
        />

        {/* Layer 3: Cream white words clipped to the exact red pill bounds */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            clipPath: `inset(0px ${clipRight}px 0px ${clipLeft}px round 18px)`,
            zIndex: 3,
          }}
        >
          {words.map((w, idx) => (
            <span
              key={`light-${activePhrase.phraseIndex}-${idx}-${w.word}`}
              style={{
                position: "absolute",
                left: wordLefts[idx],
                top: 0,
                bottom: 0,
                width: wordWidths[idx],
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontFamily: THEME.fontSans,
                fontSize,
                fontWeight: 900,
                letterSpacing: "-0.025em",
                lineHeight: 1.1,
                color: "#FAF3F0",
                textShadow: `0 2px 0 ${THEME.ink}`,
                whiteSpace: "nowrap",
              }}
            >
              {w.word}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
};

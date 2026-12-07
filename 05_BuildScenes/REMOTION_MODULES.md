# Curated Remotion Ecosystem Modules (`05_BuildScenes`)

Before spawning per-scene Builder and Critic subagents, the **Main Agent MUST**:
1. Review this reference and fetch/search `https://www.remotion.dev/docs/api` (plus any specific module docs like `/docs/paths/`, `/docs/shapes/`, `/docs/layout-utils/`) via `context-mode` (`ctx_fetch_and_index` + `ctx_search`) if a scene calls for specialized visual mechanics.
2. Include a **"Recommended Remotion Modules & Primitives for This Scene"** section in each Scene Builder subagent's prompt, explicitly naming the exact hooks, helpers, and `@remotion/*` utilities that will save time and produce the cleanest result for that scene's `stageTimeline`.

---

## Pre-Installed `@remotion/*` Packages in `Framework/05_BuildScenes/`

| Package | Key Exports | When to Recommend to a Scene Builder |
|---|---|---|
| **`remotion`** (Core) | `useCurrentFrame()`, `useVideoConfig()`, `interpolate()`, `interpolateColors()`, `spring()`, `measureSpring()`, `Easing`, `<AbsoluteFill>`, `<Sequence>`, `<Series>`, `<Loop>`, `<Freeze>`, `<Img>`, `<Audio>`, `staticFile()`, `random()` | Every scene. Use `spring()` for physical pop-ins/impacts, `interpolate()` + `Easing` for continuous trajectories, `interpolateColors()` for state changes, and `random("seed")` (never `Math.random()`) for deterministic variation. |
| **`@remotion/sfx` + Channel Audio** | `popcat` (local `public/sfx/popcat_pop.wav` signature hook), `whoosh`, `whip`, `pageTurn`, `switch`, `mouseClick`, `shutterModern`, `shutterOld`, `snapchatNotification`, `ding`, `macQuack`, `boneCrack`, `minecraftHurt`, `bruh`, `vineBoom`, `windowsXpError`, `recordScratch`, `dramaticBoomer` (wrapped via `@framework`'s `<SfxCue>`), plus 3 original auto-ducked channel BGM tracks in `public/bgm/{playful_mischief,curious_wonder,tense_unraveling}.wav` | Every scene (`3–5` action-locked cues per scene). Trigger `<SfxCue sound="..." frame={exactImpactFrame} />` on exact physical actions. `<SfxCue>` auto-calibrates each sound's volume and caps its peak `11–26 dB` below the voiceover. Note: `<ShortVideo>` automatically mounts the episode's `bgmMood` track (sidechain-ducked `+24 dB` below speech), the Frame-0 `popcat` sonic logo, and the 4 outro `popcat` mouth-pops—never spam `sound="popcat"` on spoken lip-sync! |
| **`@remotion/shapes`** | `<Arrow/>` (`makeArrow`), `<Callout/>` (`makeCallout`), `<Star/>` (`makeStar`), `<Pie/>` (`makePie`), `<Polygon/>` (`makePolygon`), `<Rect/>`, `<Circle/>`, `<Triangle/>`, `<Heart/>` | Speech/thought callouts, directional arrows, starbursts on impact/reveal, pie/share breakdowns, badges, and geometric skit props. |
| **`@remotion/paths`** | `evolvePath()`, `getPointAtLength()`, `getTangentAtLength()`, `interpolatePath()`, `getLength()`, `extendViewBox()` | Drawing lines, arrows, or charts progressively (`evolvePath(progress, path)`), moving a prop/coin/packet along a curved SVG path (`getPointAtLength`), or morphing one SVG shape into another (`interpolatePath`). |
| **`@remotion/motion-blur`** | `<Trail>`, `<CameraMotionBlur>` | High-speed Popcat sprints (`actionPose="sprint"`), fast prop throws (`<PropFlight mode="arc">`), or sudden whip-pans/impacts. |
| **`@remotion/noise`** | `noise2D(seed, x, y)`, `noise3D(seed, x, y, z)` | Organic camera shake on impact, trembling/nervous props, floating ambient motion, water/smoke ripples, or realistic market chart jitter. |
| **`@remotion/layout-utils`** | `fitText()`, `fitTextOnNLines()`, `measureText()`, `fillTextBox()` | Whenever a card, sign, price tag, or diagram label has dynamic or long text—mathematically guarantees text fits its container with zero overflow or clipping. |
| **`@remotion/animation-utils`** | `makeTransform()`, `translate()`, `rotate()`, `scale()`, `skew()`, `interpolateStyles()` | Clean, readable multi-keyframe CSS style and transform interpolation (`interpolateStyles(frame, [0, 20, 40], [{...}, {...}, {...}])`). |
| **`@remotion/transitions`** | `<TransitionSeries>`, `fade()`, `slide()`, `wipe()`, `flip()`, `clockWipe()`, `iris()`, `pushCut()`, `linearTiming()`, `springTiming()` | Multi-step internal card/diagram flips, split-screen wipes, or dramatic reveal transitions inside a scene. |
| **`@remotion/rounded-text-box`** | `createRoundedTextBox()` | Creating smooth, custom-outlined SVG text backdrops for callouts and signs. |
| **`@remotion/animated-emoji`** | `<AnimatedEmoji>` | Expressive animated emoji reactions or icon props when needed. |
| **`@remotion/google-fonts`** | `loadFont()` from `@remotion/google-fonts/SpaceGrotesk`, `Inter`, `JetBrainsMono`, `Bangers`, etc. | Guaranteeing crisp, render-blocking typography across headless PNG/MP4 renders. |
| **`@remotion/media-utils`** | `useAudioData()`, `visualizeAudio()`, `visualizeAudioWaveform()`, `createSmoothSvgPath()` | Scenes depicting audio waves, radio transmissions, sonar, or live meter bars. |
| **`@remotion/gif`** & **`@remotion/lottie`** | `<Gif>`, `<Lottie>` | Embedding synchronized GIF or Lottie assets when a scene requires external vector/raster loops. |

---

## Built-In `@framework` Rigging & Skit Primitives (`src/index.tsx`)

In addition to official `@remotion/*` packages, `@framework` provides purpose-built Popcat physical rigging:
- **`<StageActor>` & `<PopcatActor>`**:
  - Supports multi-accessory stacking (`accessories={["crown", "glasses"]}`).
  - **No stick arms/paws** — conveys actions purely through Popcat's body kinematics (`actionPose`: `"idle" | "walk" | "sprint" | "jump" | "celebrate" | "hold_proud" | "hold_overhead" | "point" | "throw" | "pickup" | "eat" | "shiver" | "slump"`) and prop placement/rotation (`pawPose` / `heldProp` sockets: `"hold_front" | "hold_overhead" | "reach_down" | "throw_windup" | "throw_release" | "eat_to_mouth" | "shock"`).
  - Supports mounting any React/SVG prop directly into the Popcat's active prop socket via `heldProp={<MyProp />}` (moves and tilts with the cat, and is automatically unflipped so text inside `heldProp` never mirrors when `flipX={true}`).
- **`getPopcatSockets({ centerX, centerY, size, flipX })`**:
  - Returns exact stage pixel coordinates `{ center, frontPaw, backPaw, overhead, mouth }` for pixel-accurate prop handoffs, throws, pickups, and eating.
- **`<PropFlight>`**:
  - Animates any prop between `from={{ x, y }}` and `to={{ x, y }}` over `[startFrame, endFrame]` with modes:
    - `"arc"`: Parabolic gravity throw with spin + landing squash-and-stretch.
    - `"pickup"`: Starts on a table/floor and springs into a Popcat's paw socket.
    - `"eat"`: Arcs into `getPopcatSockets(...).mouth`, scales down into the open O-mouth, and spawns chomp burst lines while `actionPose="eat"` rapidly chomps the jaw.
    - `"slide"`: Smooth cubic slide across a counter or diagram.
- **`interpolateActorTimeline({ timeline, actorId, localFrame, popOpen, actorPopOpen })`**:
  - Smoothly interpolates an actor's `(x, y, scale, tiltDeg, flipX, isOpen, accessories, action)` across all cues in `beat.stageTimeline`.
- **`<FramedPaintingProp>`**, **`<StageHeader>`**, **`<StageCard>`**, **`<SfxCue>`**.

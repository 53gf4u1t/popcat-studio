export { THEME } from "./theme";
export {
  computeBeatVisualPresence,
  getActiveCue,
  interpolateActorTimeline,
  type VisualWindow,
  type TimelineActorCue,
  type TimelinePropCue,
  type TimelineDiagramCue,
  type StageTimelineCue,
  type InterpolatedActorState,
} from "./choreography";
export {
  PopcatActor,
  getPopcatSockets,
  type PopcatAccessory,
  type PopcatPawPose,
  type PopcatActionPose,
  type PopcatSockets,
  type PopcatActorProps,
} from "./components/PopcatActor";
export {
  SmoothCaption,
  type PhraseTiming,
  type WordTiming,
} from "./components/SmoothCaption";
export {
  StageHeader,
  StageCard,
  CharacterDock,
  StageActor,
  PropFlight,
  FramedPaintingProp,
  SfxCue,
  SFX_SOUNDS,
  StageChoreographyProvider,
  useStageChoreography,
  type CharacterDockProps,
  type StageChoreographyState,
  type StageActorProps,
  type PropFlightProps,
  type FramedPaintingPropProps,
  type SfxCueProps,
  type SfxSoundName,
  type BgmMood,
} from "./components/StagePrimitives";
export {
  ShortVideo,
  type BeatTimingData,
  type BeatSceneRenderProps,
  type ShortVideoProps,
} from "./ShortVideo";
export {
  LikeSubscribeOutro,
  type LikeSubscribeOutroProps,
} from "./components/LikeSubscribeOutro";

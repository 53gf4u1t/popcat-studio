import { loadFont as loadJetBrainsMono } from "@remotion/google-fonts/JetBrainsMono";
import { loadFont as loadPlusJakartaSans } from "@remotion/google-fonts/PlusJakartaSans";

const { fontFamily: plusJakartaFamily } = loadPlusJakartaSans("normal", {
  weights: ["500", "600", "700", "800"],
  subsets: ["latin"],
});

const { fontFamily: jetBrainsFamily } = loadJetBrainsMono("normal", {
  weights: ["500", "700", "800"],
  subsets: ["latin"],
});

export const THEME = {
  bgCanvas: "#EEDFDC",
  bgCanvasDeep: "#E4CECA",
  bgCard: "#FAF3F0",
  bgCardAlt: "#F3E4E0",
  bgDark: "#3A1B19",
  ink: "#3A1B19",
  inkSoft: "#5C3431",
  inkMuted: "#794B4B",
  rose: "#BC7175",
  roseSoft: "#F4DFE1",
  red: "#C83A36",
  redDark: "#8F221F",
  redSoft: "#FCE6E5",
  green: "#1F7A52",
  greenSoft: "#E0F3EB",
  amber: "#CE711A",
  amberSoft: "#FDF0E1",
  gold: "#F5B82E",
  goldSoft: "#FFF4D6",
  blue: "#2B6CB0",
  blueSoft: "#EBF4FF",
  border: "#3A1B19",
  shadow: "#D2B9B3",
  fontSans: `${plusJakartaFamily}, 'Inter', -apple-system, BlinkMacSystemFont, sans-serif`,
  fontMono: `${jetBrainsFamily}, 'SF Mono', Menlo, monospace`,
};

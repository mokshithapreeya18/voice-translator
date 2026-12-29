import { defineTheme } from "@astryxdesign/core/theme";
import { themePalette } from "@astryxdesign/core/palette";
import { neutralTheme } from "@astryxdesign/theme-neutral";

// Our own theme: Astryx's neutral theme as the base, raspberry pink as the accent, light and dark.
// After editing: npx astryx theme build src/theme/voiceTheme.js
export const voiceTheme = defineTheme({
  name: "voice",
  extends: neutralTheme,
  palette: themePalette({ accent: "#b3125f", neutral: "#6f6670", recipe: "astryx-oklch-v2" }),
  typography: {
    scale: { base: 16, ratio: 1.2 },
    body: { family: "Figtree", fallbacks: '"Noto Sans Devanagari", "Noto Sans Telugu", system-ui, sans-serif' },
    heading: { family: "Bricolage Grotesque", fallbacks: '"Noto Sans Devanagari", "Noto Sans Telugu", system-ui, sans-serif' },
  },
  radius: { base: 4, multiplier: 1.5 },
  motion: { fast: 140, medium: 260, slow: 700, ratio: 0.75 },
  tokens: {
    "--color-accent": ["#b3125f", "#ff86bd"],
    "--color-on-accent": ["#ffffff", "#3a0a22"],
    "--color-accent-muted": ["#fde4ef", "#4b1731"],
    "--color-text-accent": ["#a30f55", "#ff9ccb"],
    "--color-icon-accent": ["#b3125f", "#ff86bd"],
    "--focus-outline-color": "var(--color-accent)",
    "--size-element-sm": "44px",
    "--size-element-md": "48px",
    "--size-element-lg": "56px",
  },
});

import { defineTheme } from "@astryxdesign/core/theme";

// Our own colours: lavender paper, plum for what you press, peach for the second voice. One light look on every screen.
// After editing: npx astryx theme build src/theme/voiceTheme.js
const same = (c) => [c, c];

export const voiceTheme = defineTheme({
  name: "voice",
  typography: {
    scale: { base: 16, ratio: 1.2 },
    body: { family: "Figtree", fallbacks: '"Noto Sans Devanagari", "Noto Sans Telugu", system-ui, sans-serif' },
    heading: { family: "Bricolage Grotesque", fallbacks: '"Noto Sans Devanagari", "Noto Sans Telugu", system-ui, sans-serif' },
  },
  radius: { base: 4, multiplier: 1.5 },
  motion: { fast: 140, medium: 260, slow: 700, ratio: 0.75 },
  tokens: {
    "--color-accent": same("#6b3fd4"),
    "--color-on-accent": same("#ffffff"),
    "--color-accent-muted": same("#ece4fd"),
    "--color-text-accent": same("#5a2fc2"),
    "--color-icon-accent": same("#6b3fd4"),
    "--color-background-body": same("#f7f5fb"),
    "--color-background-surface": same("#ffffff"),
    "--color-background-card": same("#ffffff"),
    "--color-background-popover": same("#ffffff"),
    "--color-background-muted": same("#efebf7"),
    "--color-text-primary": same("#231a33"),
    "--color-text-secondary": same("#5b5274"),
    "--color-icon-primary": same("#231a33"),
    "--color-icon-secondary": same("#5b5274"),
    "--color-border": same("#e3ddf0"),
    "--color-border-emphasized": same("#877da6"),
    "--focus-outline-color": "var(--color-accent)",
    "--size-element-sm": "44px",
    "--size-element-md": "48px",
    "--size-element-lg": "56px",
  },
});

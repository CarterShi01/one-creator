export const cockpitTokens = {
  /** Palette values live in design/styles/tokens.css; the palettes themselves in design/appearance.ts. */
  space: { 1: "4px", 2: "8px", 3: "12px", 4: "16px", 5: "20px", 6: "24px", 7: "28px", 8: "32px", 10: "40px", 12: "48px" },
  shell: { topbar: "44px", navigation: "220px", navigationCollapsed: "64px" },
  radius: { none: "0", small: "4px", medium: "6px", large: "8px" },
  motion: { trace: "120ms", standard: "180ms" },
} as const;

export type CockpitDensity = "comfortable" | "compact";

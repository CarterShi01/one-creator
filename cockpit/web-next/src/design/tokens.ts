export const cockpitTokens = {
  color: {
    light: {
      canvas: "#eef2f4", workspace: "#fafbfc", instrument: "#ffffff", graphite: "#172029",
      steel: "#586a78", trace: "#087c89", traceSoft: "#e7f3f4", attention: "#9a5a00", critical: "#b4232d",
    },
    dark: {
      canvas: "#0d1217", workspace: "#121920", instrument: "#18212a", graphite: "#e7edf2",
      steel: "#93a3b0", trace: "#54c8d3", traceSoft: "#18373c", attention: "#e2a84b", critical: "#f1747c",
    },
  },
  space: { 1: "4px", 2: "8px", 3: "12px", 4: "16px", 5: "20px", 6: "24px", 7: "28px", 8: "32px", 10: "40px", 12: "48px" },
  shell: { topbar: "48px", navigation: "224px", navigationCollapsed: "64px" },
  radius: { none: "0", small: "4px", medium: "8px" },
  motion: { trace: "120ms", standard: "180ms" },
} as const;

export type CockpitThemeIntent = "light" | "dark" | "high-contrast";
export type CockpitDensity = "comfortable" | "compact";

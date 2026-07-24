import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // 语义色:红=要你现在看,黄=待你裁决,灰=背景噪音
        alarm: "#dc2626",
        gate: "#d97706",
        calm: "#6b7280",
      },
    },
  },
  plugins: [],
};

export default config;

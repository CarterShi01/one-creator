import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "OPC Cockpit",
  description: "带宽有界的感知 + 动作 tip",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

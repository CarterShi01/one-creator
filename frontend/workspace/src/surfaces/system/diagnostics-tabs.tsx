import { PageTabs } from "@/ui";

export type DiagnosticsPage = "health" | "architecture";

export function diagnosticsHref(page: DiagnosticsPage): string {
  return `/cockpit?v=system&system=${page}`;
}

/** 系统 › 诊断 has two pages: 健康 and 架构. */
export function DiagnosticsTabs({ current, onNavigate }: { readonly current: DiagnosticsPage; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="诊断" current={current} onNavigate={onNavigate} items={[
    { id: "health", label: "健康", href: diagnosticsHref("health") },
    { id: "architecture", label: "架构", href: diagnosticsHref("architecture") },
  ]} />;
}

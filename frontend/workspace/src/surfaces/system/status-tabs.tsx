import { PageTabs } from "@/ui";

export type StatusPage = "health" | "architecture";

export function statusHref(page: StatusPage): string {
  return `/cockpit?v=system&system=${page}`;
}

/** 主机 › 运行状态 has two views: 健康 and 架构. */
export function StatusTabs({ current, onNavigate }: { readonly current: StatusPage; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="运行状态" level="view" current={current} onNavigate={onNavigate} items={[
    { id: "health", label: "健康", href: statusHref("health") },
    { id: "architecture", label: "架构", href: statusHref("architecture") },
  ]} />;
}

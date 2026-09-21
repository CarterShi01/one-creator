import { PageTabs } from "@/ui";

export type MemoryView = "library" | "long-term" | "tasks";

export function memoryHref(view: MemoryView, values: Readonly<Record<string, string | undefined>> = {}): string {
  const params = new URLSearchParams({ v: "memory" });
  if (view !== "library") params.set("memory_view", view);
  for (const [key, value] of Object.entries(values)) if (value) params.set(key, value);
  return `/?${params.toString()}`;
}

export function MemoryTabs({ active, onNavigate }: {
  readonly active: MemoryView;
  readonly onNavigate: (href: string) => void;
}) {
  return <PageTabs label="记忆工作视角" current={active} onNavigate={onNavigate} items={[
    { id: "library", label: "资料库", href: memoryHref("library") },
    { id: "long-term", label: "长期记忆", href: memoryHref("long-term") },
    { id: "tasks", label: "任务记录", href: memoryHref("tasks") },
  ]} />;
}

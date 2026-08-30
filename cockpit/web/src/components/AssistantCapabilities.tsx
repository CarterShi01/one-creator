import { useQuery } from "@tanstack/react-query";
import { Boxes, CircleCheck, CircleHelp, TriangleAlert } from "lucide-react";
import { fetchAssistantCapabilities, fetchAssistantComponents } from "../api";
import { RefLink } from "./RefLink";
import { RouteLink } from "./RouteLink";

function object(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

export function AssistantCapabilities() {
  const capabilities = useQuery({
    queryKey: ["assistant", "capabilities"], queryFn: fetchAssistantCapabilities, staleTime: 30_000,
  });
  const components = useQuery({
    queryKey: ["assistant", "components"], queryFn: fetchAssistantComponents, staleTime: 30_000,
  });
  const rows = Array.isArray(components.data?.owned)
    ? components.data.owned.map(object).filter((row): row is Record<string, unknown> => row !== null)
    : [];
  const dependencies = Array.isArray(components.data?.dependencies)
    ? components.data.dependencies.map(object).filter((row): row is Record<string, unknown> => row !== null)
    : [];
  const ready = capabilities.data?.ok === true || capabilities.data?.resident === true;

  return (
    <div className="grid gap-4">
      <section className="rounded-xl border p-4" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <div className="flex items-start justify-between gap-3">
          <div><h2 className="m-0 text-sm font-semibold">Resident Hermes</h2>
            <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>唯一常驻 Agent · Session、cron、IM 与外部事件共享同一个 Home</p></div>
          <span className="oc-tag" style={{ color: ready ? "var(--ok)" : "var(--warn)" }}>
            {ready ? <CircleCheck size={12} aria-hidden /> : <CircleHelp size={12} aria-hidden />}{ready ? "会话 API 可用" : "会话状态未知"}
          </span>
        </div>
        {capabilities.isError && <p className="mt-3 text-xs" style={{ color: "var(--warn)" }}>Resident capability probe 暂不可用。</p>}
      </section>
      {components.isError && (
        <section className="rounded-xl border p-3" role="alert" style={{ borderColor: "var(--warn)", background: "var(--panel)" }}>
          <div className="flex items-start gap-2">
            <TriangleAlert size={15} aria-hidden style={{ color: "var(--warn)", flex: "0 0 auto" }} />
            <div className="min-w-0">
              <p className="m-0 text-sm font-medium">组件状态暂不可用</p>
              <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
                会话 API 与 Operations 组件投影是两条独立链路；下方空白不代表没有组件。
              </p>
              <button type="button" className="oc-link mt-2 text-xs" onClick={() => void components.refetch()}>
                重新读取组件状态
              </button>
            </div>
          </div>
        </section>
      )}
      <section>
        <div className="mb-2 flex items-center gap-2"><Boxes size={15} aria-hidden /><h2 className="m-0 text-sm font-semibold">Hermes 自有组件</h2></div>
        <div className="grid gap-2 sm:grid-cols-2">
          {rows.map((row, index) => {
            const state = String(row.state ?? row.health ?? "unknown");
            const bad = state === "red" || state === "failed" || state === "unavailable";
            const objectId = typeof row.name === "string" && row.name ? row.name : null;
            const objectRef = typeof row.ref === "string" && row.ref ? row.ref : null;
            const title = String(row.title ?? row.name ?? row.ref ?? "Hermes component");
            return <article key={String(row.ref ?? row.name ?? index)} className="rounded-xl border p-3" style={{ borderColor: bad ? "var(--warn)" : "var(--line)", background: "var(--panel)" }}>
              <p className="m-0 text-sm font-medium">{objectRef
                ? <RefLink refItem={{ label: title, href: objectRef }} />
                : objectId ? <RouteLink route={{ v: "map", kind: "infra", obj: `infra:${objectId}` }}
                    title="查看承载这个组件的基础设施对象">{title} →</RouteLink> : title}</p>
              <p className="mono m-0 mt-1 text-[10px]" style={{ color: "var(--muted)" }}>{String(row.owner_ref ?? "hermes")}</p>
              <p className="m-0 mt-2 flex items-center gap-1 text-xs" style={{ color: bad ? "var(--warn)" : "var(--ink-dim)" }}>
                {bad && <TriangleAlert size={12} aria-hidden />}{state}
              </p>
            </article>;
          })}
        </div>
        {!rows.length && !components.isPending && !components.isError && <p className="text-xs" style={{ color: "var(--muted)" }}>
          Operations 声明中还没有 Hermes-owned 组件。
        </p>}
      </section>
      <section>
        <div className="mb-2 flex items-center gap-2"><Boxes size={15} aria-hidden /><h2 className="m-0 text-sm font-semibold">共享能力与连接</h2></div>
        <div className="grid gap-2 sm:grid-cols-2">
          {dependencies.map((row, index) => {
            const state = String(row.health_state ?? "unknown");
            const bad = state === "red" || state === "failed" || state === "unavailable";
            const objectId = typeof row.id === "string" && row.id ? row.id : null;
            const title = String(row.id ?? "shared runtime");
            return <article key={String(row.id ?? index)} className="rounded-xl border p-3" style={{ borderColor: bad ? "var(--warn)" : "var(--line)", background: "var(--panel)" }}>
              <div className="flex items-center justify-between gap-2">
                <p className="m-0 text-sm font-medium">{objectId
                  ? <RouteLink route={{ v: "map", kind: "infra", obj: `infra:${objectId}` }}
                      title="查看共享运行组件">{title} →</RouteLink>
                  : title}</p>
                <span className="oc-tag">共享</span>
              </div>
              <p className="mono m-0 mt-1 text-[10px]" style={{ color: "var(--muted)" }}>{String(row.owner ?? "unknown owner")}</p>
              <p className="m-0 mt-2 flex items-center gap-1 text-xs" style={{ color: bad ? "var(--warn)" : "var(--ink-dim)" }}>
                {bad && <TriangleAlert size={12} aria-hidden />}{state}
              </p>
            </article>;
          })}
        </div>
        {!dependencies.length && !components.isPending && !components.isError && <p className="text-xs" style={{ color: "var(--muted)" }}>runtime descriptor 中还没有声明 Resident 依赖。</p>}
      </section>
      <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
        共享依赖来自各 owner 的 runtime descriptor；这里只投影消费关系和健康证据，不复制或接管它们的事实。
      </p>
    </div>
  );
}

import { RefreshCw, TriangleAlert } from "lucide-react";

/** §6 loading 态:骨架屏(顶栏 + 两区轮廓)。不转圈、不跳动 —— 取景框要稳。 */
export function ShellSkeleton() {
  return (
    <div className="grid min-h-screen grid-rows-[auto_minmax(0,1fr)]" aria-busy="true" aria-label="加载中">
      <div
        className="oc-topbar min-h-[64px] border-b px-4 py-2.5"
        style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
      >
        <Bar w="42%" />
        <Bar w="100%" />
        <Bar w="180px" />
      </div>
      <div className="oc-layout">
        <div className="oc-rail grid gap-2 px-2.5 py-3.5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          {[0, 1, 2, 3].map((i) => (
            <Bar key={i} w="100%" h="28px" />
          ))}
        </div>
        <div className="grid content-start gap-2 px-[18px] pt-4">
          {[0, 1, 2].map((i) => (
            <Bar key={i} w="min(980px, 100%)" h="86px" />
          ))}
        </div>
      </div>
    </div>
  );
}

function Bar({ w, h = "18px" }: { w: string; h?: string }) {
  // 与列表骨架同一套 shimmer(见 .oc-skeleton):两处加载态长得一样,人才认得出"这是在等"
  return <span className="oc-skeleton block" style={{ width: w, height: h }} />;
}

/** §6 error 态:整屏一条"快照拉取失败,重试"。不白屏、不静默。 */
export function ShellError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="grid min-h-screen place-items-center p-6">
      <div
        className="grid max-w-[560px] gap-3 rounded-[10px] border p-5"
        style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
      >
        <strong className="flex items-center gap-2" style={{ color: "var(--crit)" }}>
          <TriangleAlert size={15} aria-hidden />
          快照拉取失败
        </strong>
        <p className="mono m-0 text-xs break-words" style={{ color: "var(--ink-dim)" }}>
          {message}
        </p>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          面板只投影不持真相:拉不到快照就没有可信内容可显示 —— 这里刻意不拿缓存冒充现状。
        </p>
        <button type="button" onClick={onRetry} className="oc-action-primary-btn action-primary w-fit">
          <RefreshCw size={13} aria-hidden />
          重试
        </button>
      </div>
    </div>
  );
}

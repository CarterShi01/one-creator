import { Button, Label, Spinner } from "@patternfly/react-core";

export type ProbeState = "checking" | "passed" | "failed";

export interface ProbeLine {
  label: string;
  state: ProbeState;
  detail: string;
}

export interface DeploymentProbeViewProps {
  channel: string;
  buildRevision: string;
  overallState: ProbeState;
  lines: ProbeLine[];
  legacyHref: string;
  previewHref?: string;
  onRetry: () => void;
}

const stateText: Record<ProbeState, string> = {
  checking: "验证中",
  passed: "通过",
  failed: "需要处理",
};

export function DeploymentProbeView({
  channel,
  buildRevision,
  overallState,
  lines,
  legacyHref,
  previewHref,
  onRetry,
}: DeploymentProbeViewProps) {
  return (
    <main className="oc-probe-shell">
      <a className="oc-skip-link" href="#verification">跳到验证结果</a>

      <header className="oc-probe-masthead">
        <a className="oc-wordmark" href="/" aria-label="Cockpit Next 首页">
          <span className="oc-wordmark-mark">OC</span>
          <span>Cockpit Next</span>
        </a>
        <div className="oc-build-stamp" aria-label={`构建版本 ${buildRevision}`}>
          <span>CHANNEL / {channel.toUpperCase()}</span>
          <strong>{buildRevision}</strong>
        </div>
      </header>

      <section className="oc-probe-intro" aria-labelledby="probe-title">
        <div className="oc-intro-copy">
          <p className="oc-kicker">M1 · deployment checkpoint</p>
          <h1 id="probe-title">新座舱已经独立点亮。</h1>
          <p>
            这一页只证明四件事：Next 产物、Panel API、当前身份和 Legacy 隔离。
            业务页面将在后续 Milestone 逐面接入。
          </p>
        </div>
        <div className="oc-overall" data-state={overallState} role="status" aria-live="polite">
          <span className="oc-overall-symbol" aria-hidden>
            {overallState === "checking" ? <Spinner size="md" /> : overallState === "passed" ? "✓" : "!"}
          </span>
          <span>
            <small>CHECKPOINT</small>
            <strong>{stateText[overallState]}</strong>
          </span>
        </div>
      </section>

      <section className="oc-verification" id="verification" aria-labelledby="verification-title">
        <div className="oc-section-heading">
          <p>Verification path</p>
          <h2 id="verification-title">启动链路</h2>
        </div>

        <ol className="oc-probe-trace">
          {lines.map((line, index) => (
            <li key={line.label} data-state={line.state}>
              <span className="oc-trace-index" aria-hidden>{String(index + 1).padStart(2, "0")}</span>
              <span className="oc-trace-node" aria-hidden />
              <span className="oc-trace-copy">
                <strong>{line.label}</strong>
                <small>{line.detail}</small>
              </span>
              <Label
                color={line.state === "passed" ? "green" : line.state === "failed" ? "red" : "blue"}
                isCompact
              >
                {stateText[line.state]}
              </Label>
            </li>
          ))}
        </ol>
      </section>

      <footer className="oc-probe-footer">
        <p>
          <span>Current scope</span>
          这是发布与身份探针，不代表任何业务 Surface 已迁移。
        </p>
        <div className="oc-probe-actions">
          {overallState === "failed" ? <Button variant="secondary" onClick={onRetry}>重新验证</Button> : null}
          {previewHref ? <a className="oc-preview-link" href={previewHref}>查看 M3 界面骨架</a> : null}
          <a className="oc-legacy-link" href={legacyHref}>打开现有 Cockpit <span aria-hidden>↗</span></a>
        </div>
      </footer>
    </main>
  );
}

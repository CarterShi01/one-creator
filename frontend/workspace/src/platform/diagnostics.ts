import { peekRequestEpoch, requestEpoch } from "./request-context";

export type DiagnosticType = "lifecycle" | "navigation" | "action" | "request" | "push" | "error" | "host";
export interface DiagnosticEntry {
  readonly operationId: string | null;
  readonly type: DiagnosticType;
  readonly content: Readonly<Record<string, string | number | undefined>>;
}
export interface DiagnosticRecord extends DiagnosticEntry {
  readonly time: string;
  readonly sessionId: string;
}
export interface DiagnosticRequestInit extends RequestInit {
  /** Local transport metadata, ignored by the browser's native fetch. */
  readonly diagnosticOperationId?: string | null;
  readonly diagnosticConnectionEpoch?: number | null;
}
export interface DiagnosticSnapshot {
  readonly sessionId: string;
  readonly enabled: boolean;
  readonly error: string | null;
  readonly records: readonly DiagnosticRecord[];
}
export interface DiagnosticsBridge {
  readonly capturesRequests?: boolean;
  append(entry: DiagnosticEntry): Promise<void>;
  read(operationId?: string | null): Promise<DiagnosticSnapshot>;
  setEnabled(enabled: boolean): Promise<DiagnosticSnapshot>;
  clear(): Promise<DiagnosticSnapshot>;
  export(): Promise<boolean>;
  onOpen?(listener: () => void): () => void;
}

let sink: DiagnosticsBridge | null = null;
let operationId: string | null = null;
let navigationOperationId: string | null = null;
let warned = false;
const ACTION_NAMES = new Set([
  "重新读取", "重新连接", "连接设置", "继续登录", "退出登录", "确认", "取消", "保存",
  "关闭", "返回", "前往", "展开侧栏", "收起侧栏", "项目目录", "诊断", "导出诊断日志",
  "清空日志", "刷新日志", "暂停", "恢复", "提交", "删除", "已读", "稍后提醒", "登录", "连接",
  "标记已读", "确认完成", "两小时后提醒", "发送回答", "继续", "改方向", "停止", "确认停止", "发送方向",
  "批准", "拒绝", "预览", "应用", "上传", "导出", "创建", "归档", "刷新", "知道了",
  "桌面设置", "检查更新", "下载更新", "重启并安装", "保存快捷键",
  "查看计划", "批准这一版计划", "驳回这一版", "重试这一版更新", "批准保存", "拒绝保存",
  "批准进入实施", "驳回草案", "标记完成", "开启通知", "关闭此设备通知", "发送测试通知",
  "在此入口接收通知", "在手机入口接收通知", "确认导入", "返回工作",
  "应用设置", "检查连接", "检查 OC 应用更新", "重启并更新", "现在检查", "断开", "换一台主机", "重新授权这台电脑",
  "停止这台电脑上的 OC", "启动这台电脑上的 OC", "复制连接信息", "准备卸载", "修改访问地址", "更换地址", "断开并选择",
]);

export function diagnosticId(): string { return globalThis.crypto.randomUUID(); }
export function currentOperationId(): string | null { return operationId; }
export function currentNavigationOperationId(): string | null { return navigationOperationId; }
export function withOperation<T>(id: string | null, action: () => T): T {
  const previous = operationId;
  operationId = id;
  try { return action(); }
  finally { operationId = previous; }
}
export function configureDiagnostics(bridge: DiagnosticsBridge | null): void { sink = bridge; }

export function recordDiagnostic(type: DiagnosticType, content: DiagnosticEntry["content"], operation = operationId): void {
  if (!sink || (type === "request" && sink.capturesRequests)) return;
  void sink.append({ type, content, operationId: operation }).catch(() => {
    if (!warned) { warned = true; console.warn("OC diagnostics: local log storage unavailable"); }
  });
}

export function beginOperation(content: DiagnosticEntry["content"]): string {
  operationId = diagnosticId();
  const current = operationId;
  recordDiagnostic("action", content, current);
  setTimeout(() => { if (operationId === current) operationId = null; }, 0);
  return current;
}

export function recordNavigation(from: string, to: string): void {
  if (!operationId) beginOperation({ event: "navigate", control: "background" });
  navigationOperationId = operationId;
  recordDiagnostic("navigation", { event: "navigate", from, to });
}

/** Only closed action labels cross this port, never arbitrary DOM text or form values. */
export function installDiagnosticCapture(target: Window): () => void {
  let clicked = false;
  const selector = "button, a, [role='button'], input[type='submit'], input[type='checkbox'], input[type='radio'], select, summary";
  const click = (event: Event) => {
    const previousEpoch = peekRequestEpoch();
    const epoch = requestEpoch();
    const element = event.target instanceof Element ? event.target.closest<HTMLElement>(selector) : null;
    if (!element) return;
    clicked = true;
    setTimeout(() => { clicked = false; }, 0);
    const controls = [...target.document.querySelectorAll(selector)];
    const label = element.getAttribute("data-diagnostic-action") ?? element.getAttribute("aria-label") ?? element.textContent?.trim();
    const operation = beginOperation({
      event: "click", control: element.tagName === "A" ? "link"
        : element.tagName === "SELECT" ? "select" : element.tagName === "SUMMARY" ? "disclosure"
          : element.matches("input[type='checkbox'], input[type='radio']") ? "toggle" : "button",
      ordinal: controls.indexOf(element),
      name: label && ACTION_NAMES.has(label) ? label : undefined,
    });
    if (previousEpoch !== epoch) {
      recordDiagnostic("error", { event: "scope-changed" }, operation);
      event.preventDefault(); event.stopImmediatePropagation();
    }
  };
  const submit = (event: Event) => {
    const previousEpoch = peekRequestEpoch();
    const epoch = requestEpoch();
    if (!clicked) beginOperation({ event: "click", control: "submit" });
    if (previousEpoch !== epoch) { recordDiagnostic("error", { event: "scope-changed" }); event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const fileChange = (event: Event) => {
    if (!(event.target instanceof Element) || !event.target.matches("input[type='file']")) return;
    const previousEpoch = peekRequestEpoch();
    const epoch = requestEpoch();
    beginOperation({ event: "click", control: "background", name: "上传" });
    if (previousEpoch !== epoch) {
      recordDiagnostic("error", { event: "scope-changed" });
      event.preventDefault(); event.stopImmediatePropagation();
    }
  };
  const error = (event: ErrorEvent) => recordDiagnostic("error", { event: "uncaught", error: event.error instanceof Error ? event.error.name : "Error" });
  const fileDrop = (event: DragEvent) => {
    if (!event.dataTransfer?.files.length) return;
    const previousEpoch = peekRequestEpoch(), epoch = requestEpoch();
    beginOperation({ event: "click", control: "background", name: "上传" });
    if (previousEpoch !== epoch) {
      recordDiagnostic("error", { event: "scope-changed" });
      event.preventDefault(); event.stopImmediatePropagation();
    }
  };
  const rejection = (event: PromiseRejectionEvent) => recordDiagnostic("error", { event: "unhandled-rejection", error: event.reason instanceof Error ? event.reason.name : "Error" });
  let href = `${target.location.pathname}${target.location.search}`;
  const navigate = () => {
    const next = `${target.location.pathname}${target.location.search}`;
    recordNavigation(href, next);
    href = next;
  };
  target.document.addEventListener("click", click, true);
  target.document.addEventListener("submit", submit, true);
  target.document.addEventListener("change", fileChange, true);
  target.addEventListener("drop", fileDrop, true);
  target.addEventListener("error", error);
  target.addEventListener("unhandledrejection", rejection);
  target.addEventListener("popstate", navigate);
  target.addEventListener("cockpit-route-change", navigate);
  return () => {
    target.document.removeEventListener("click", click, true);
    target.document.removeEventListener("submit", submit, true);
    target.document.removeEventListener("change", fileChange, true);
    target.removeEventListener("drop", fileDrop, true);
    target.removeEventListener("error", error);
    target.removeEventListener("unhandledrejection", rejection);
    target.removeEventListener("popstate", navigate);
    target.removeEventListener("cockpit-route-change", navigate);
  };
}

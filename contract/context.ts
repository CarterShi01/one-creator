/**
 * Context 平面契约 —— **权威在私域** `one-creator/context/core/carriers.yaml`,
 * 生成物为 `one-creator/context/.gen/context-protocol.v1.json`;本文件是它的 TS 镜像
 * (同 intent.ts / consult.ts 的镜像范式,不引入 codegen 工具链)。
 *
 * Context 是**横切面(plane)不是第六个域**:五域回答“工作怎么分配”,承载回答
 * “每一层的上下文用什么承载、按什么规矩流动”。故这里**没有**、也不应有导航频道。
 *
 * 同步姿势(私域先、Cockpit 后):
 *   python3 ../one-creator/context/materialize/compile/gen-contracts.py
 *   # 比对 contractSha256 与下面的 CONTEXT_CONTRACT_SHA256,不同则按新产物更新本文件
 */

/** 上下文流向。向上给人现在看 · 向下给未来编译用 · 横向给同期其他手 · 向内是系统自描述。 */
export const CARRIER_DIRECTIONS = ["upward", "downward", "sideways", "inward"] as const;
export type CarrierDirection = (typeof CARRIER_DIRECTIONS)[number];

/** planned 是一等状态:已声明未实现,不是缺陷。 */
export const CARRIER_STATUSES = ["implemented", "planned"] as const;
export type CarrierStatus = (typeof CARRIER_STATUSES)[number];

export interface ContextCarrier {
  /** 稳定 id。 */
  carrier: string;
  title: string;
  direction: CarrierDirection;
  substrate: string[];
  scope: string[];
  lifecycle: string;
  owner_model: string;
  status: CarrierStatus;
  /** `context_read` 认的 URI scheme(含 `://`);null = 尚不可读。 */
  read_scheme: string | null;
}

export interface ContextProtocol {
  schemaVersion: 1;
  package: "one-creator-context";
  contractSha256: string;
  directions: CarrierDirection[];
  /** 裸 scheme 名,供 `new URL(...).protocol` 之外的朴素前缀比对。 */
  readSchemes: string[];
  carriers: ContextCarrier[];
  counts: { carriers: number; planned: number };
}

/** 与 `.gen/context-protocol.v1.json` 同版本;换版必须同时换这一行。 */
export const CONTEXT_CONTRACT_SHA256 =
  "0e1650470660b0d92d618282a96850196912dbd2a72755f5fa3988d9d49fe063";

export const CONTEXT_PROTOCOL: ContextProtocol = {
  schemaVersion: 1,
  package: "one-creator-context",
  contractSha256: CONTEXT_CONTRACT_SHA256,
  directions: ["upward", "downward", "sideways", "inward"],
  readSchemes: ["artifact", "memory", "repo", "runlog"],
  counts: { carriers: 5, planned: 1 },
  carriers: [
    {
      carrier: "artifact",
      title: "产物(WorkItem 正式交付物)",
      direction: "sideways",
      substrate: ["task-store", "external"],
      scope: ["task"],
      lifecycle: "immutable-after-terminal",
      owner_model: "immutable-after-terminal",
      status: "implemented",
      read_scheme: "artifact://",
    },
    {
      carrier: "memory",
      title: "记忆(有界精选,每轮注入系统提示)",
      direction: "downward",
      substrate: ["git"],
      scope: ["global", "project"],
      lifecycle: "curated-bounded",
      owner_model: "promote-gate",
      status: "implemented",
      read_scheme: "memory://",
    },
    {
      carrier: "records",
      title: "记录(知识面 + 工作面文档)",
      direction: "sideways",
      substrate: ["git"],
      scope: ["project"],
      lifecycle: "two-plane",
      owner_model: "single-writer",
      status: "implemented",
      read_scheme: "repo://",
    },
    {
      carrier: "runlog",
      title: "运行日志(对话/运行细节,无门槛全收)",
      direction: "downward",
      substrate: ["git"],
      scope: ["project"],
      lifecycle: "append-only-unbounded",
      owner_model: "system-generated",
      status: "planned",
      read_scheme: "runlog://",
    },
    {
      carrier: "semantic",
      title: "语义卡(Semantic Catalog)",
      direction: "inward",
      substrate: ["git"],
      scope: ["global"],
      lifecycle: "content-addressed",
      owner_model: "single-writer",
      status: "implemented",
      read_scheme: null,
    },
  ],
};

export const DIRECTION_LABEL: Record<CarrierDirection, string> = {
  upward: "向上 · 给人现在看",
  downward: "向下 · 给未来编译用",
  sideways: "横向 · 给同期其他手",
  inward: "向内 · 系统自描述",
};

const BY_SCHEME = new Map<string, ContextCarrier>(
  CONTEXT_PROTOCOL.carriers
    .filter((carrier): carrier is ContextCarrier & { read_scheme: string } => carrier.read_scheme != null)
    .map((carrier) => [carrier.read_scheme.split("://", 1)[0], carrier]),
);

/**
 * 把一个 ref 的 href 归到承载;不是承载的 ref(`agent://` / `infra://` 等控制面引用)返回 null。
 * 归不到就是归不到 —— 不猜、不兜底成某个默认承载。
 */
export function carrierOfHref(href: string): ContextCarrier | null {
  const scheme = String(href ?? "").split("://", 1)[0];
  if (!scheme || scheme === href) return null;
  return BY_SCHEME.get(scheme) ?? null;
}

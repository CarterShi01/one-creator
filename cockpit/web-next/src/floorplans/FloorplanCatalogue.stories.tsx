import type { Meta, StoryObj } from "@storybook/react-vite";
import {
  F0ContextShell,
  F2ObjectWorkspace,
  F3IndexReader,
  F5DenseOperations,
  FloorplanFrame,
  floorplanDefinitions,
  type FloorplanFrameProps,
} from "./floorplans";
import { AccessibleIndex, ContextTrace, EvidenceFooter, IdentityJudgementBand } from "@/ui/patterns";

const route = { canonicalHref: "/?v=map&kind=projects&obj=project%3Aalgorithm_practice", restorationKey: "project-title" };
const trace = <ContextTrace segments={[
  { id: "space", label: "Context", value: "空间", href: "/?v=map&kind=projects" },
  { id: "project", label: "Object", value: "algorithm_practice", current: true },
  { id: "material", label: "Material", value: "概览" },
]} />;
const identity = <IdentityJudgementBand
  eyebrow="Project · active"
  title="algorithm_practice"
  meta="算法训练 · Founder 可见"
  judgement={<><strong>下一步</strong><br />验证“DP 的瓶颈是状态定义”这一判断，再决定训练配比。</>}
  actions={<button type="button">记录进展</button>}
/>;
const evidence = <EvidenceFooter observedAt="2026-09-01T17:12:00+08:00" items={[
  { label: "Truth", value: "Project declaration" },
  { label: "Freshness", value: "刚刚更新" },
]} />;

function ObjectFixture(props: Partial<FloorplanFrameProps>) {
  return <F2ObjectWorkspace
    label="Project 概览"
    route={route}
    trace={trace}
    identity={identity}
    toolbar={<><button type="button">概览</button><button type="button">意图</button><button type="button">记忆</button><button type="button">任务</button></>}
    primary={<div style={{ maxWidth: 820, padding: "var(--oc-page-gutter)" }}><h2>当前方向</h2><p>本周已完成 5/8 道数组与字符串练习。不要直接增加题量，先记录状态选择、转移推导、实现和调试耗时。</p></div>}
    detail={<AccessibleIndex label="关联对象" selectedId="task-305" items={[
      { id: "task-305", label: "Task #305 · DP 状态定义复盘", description: "进行中", group: "Task" },
      { id: "goal-growth", label: "保持刻意练习节奏", description: "Goal 关联", group: "Goal" },
    ]} />}
    evidence={evidence}
    {...props}
  />;
}

const meta = {
  title: "M3/Floorplan catalogue",
  component: ObjectFixture,
  parameters: { layout: "fullscreen" },
} satisfies Meta<typeof ObjectFixture>;

export default meta;
type Story = StoryObj<typeof meta>;

export const ObjectWorkspace1440: Story = { parameters: { viewport: { defaultViewport: "desktop" } } };
export const ObjectWorkspace390: Story = { parameters: { viewport: { defaultViewport: "mobile1" } } };
export const Loading: Story = { args: { state: "loading" } };
export const Empty: Story = { args: { state: "empty" } };
export const Error: Story = { args: { state: "error", onRetry: () => undefined } };
export const Partial: Story = { args: { state: "partial" } };
export const Unavailable: Story = { args: { state: "unavailable" } };

const manyItems = Array.from({ length: 1000 }, (_, index) => ({
  id: `note-${index}`,
  label: `笔记 ${String(index + 1).padStart(4, "0")} · 一段用于验证千条索引稳定性的中文长标题`,
  description: index % 3 === 0 ? "今天更新" : "历史记录",
  group: index % 2 ? "Knowledge" : "Daily",
}));

export const ThousandItemIndex: Story = {
  render: () => <div style={{ height: "100vh", overflow: "hidden" }}><F3IndexReader
    label="千条知识索引"
    route={{ canonicalHref: "/?v=memory", restorationKey: "note-0" }}
    toolbar={<><label htmlFor="note-search">搜索</label><input id="note-search" /></>}
    secondary={<div style={{ height: "100%", overflow: "auto" }}><AccessibleIndex items={manyItems} selectedId="note-0" /></div>}
    primary={<article style={{ maxWidth: "var(--oc-reader-measure)", padding: "var(--oc-page-gutter)" }}><h1>笔记 0001</h1><p>读者宽度保持稳定，长文本不会把索引和详情挤出工作面。</p></article>}
  /></div>,
};

export const DenseOperationsDark: Story = {
  render: () => <div data-oc-theme="dark" style={{ minHeight: "100vh" }}><F5DenseOperations
    label="基础设施健康"
    state="partial"
    route={{ canonicalHref: "/?v=onboarding&system=health", restorationKey: "health-table" }}
    identity={<IdentityJudgementBand eyebrow="System · health" title="运行健康" judgement="北京侧 payload 已陈旧；其余来源正常。" />}
    toolbar={<><button type="button">全部来源</button><button type="button">只看异常</button></>}
    primary={<table id="health-table" tabIndex={-1} style={{ width: "100%" }}><thead><tr><th>来源</th><th>状态</th><th>新鲜度</th></tr></thead><tbody><tr><td>Object DB</td><td>正常</td><td>2 分钟</td></tr><tr><td>北京生成器</td><td>陈旧</td><td>78 天</td></tr></tbody></table>}
  /></div>,
};

const businessFixtures = {
  "F1-attention-worklist": ["今日分诊", "3 条需要判断 · 1 条来源不可用"],
  "F2-object-workspace": ["Project 概览", "algorithm_practice · 当前 Gap 与下一步"],
  "F3-list-object": ["目标空间", "first-3-users · 2026-Q4"],
  "F3-index-reader": ["Project Memory", "DP 状态定义复盘 · 观测于今天"],
  "F4-hierarchy-browser": ["Project Intent", "目的 → 约束 → 假设 → 证据"],
  "F5-dense-operations": ["基础设施健康", "北京 payload 陈旧 · 其余来源正常"],
  "F6-board-task-object": ["Project Tasks", "Task #305 · DP 状态定义复盘"],
  "F7-graph-object-detail": ["团队能力全景", "Founder → CTO → Frontend · 可访问索引同步"],
  "F8-conversation": ["Resident Assistant", "当前会话 · 12 条消息 · streaming ready"],
  "F9-embedded-workbench": ["Execution", "Task #305 → Attempt #18 → Session pending"],
  "F10-settings-admission": ["系统连接", "Omnigent 已连接 · Lark 需要重新认证"],
} as const;

export const F0ThroughF10BusinessFixtures: Story = {
  render: () => <F0ContextShell
    label="F0–F10 业务 fixture 完整目录"
    systemBar={<div style={{ height: 48, padding: 16, color: "white", background: "#172029" }}>OC · Floorplans</div>}
    navigation={<div style={{ padding: 16 }}><strong>Floorplans</strong><p>真实 Cockpit 业务语义</p></div>}
    workspace={<div style={{ display: "grid", gap: 24, padding: 24 }}>
      {Object.entries(floorplanDefinitions).map(([id, definition]) => {
        const [title, description] = businessFixtures[id as keyof typeof businessFixtures];
        return <FloorplanFrame
          key={id}
          floorplan={id as keyof typeof floorplanDefinitions}
          label={`${id} ${definition.name}`}
          route={{ canonicalHref: `/?fixture=${id}`, restorationKey: `${id}-title` }}
          identity={<IdentityJudgementBand eyebrow={id} title={title} judgement={description} />}
          toolbar={<button type="button">当前范围</button>}
          primary={<article id={`${id}-title`} tabIndex={-1} style={{ minHeight: 160, padding: 24 }}><h2>{title}</h2><p>{description}</p><small>Slots · {definition.slots.join(" / ")}</small></article>}
          detail={<AccessibleIndex label={`${title}索引`} items={[{ id: `${id}-evidence`, label: "当前证据", description: description }]} />}
          evidence={<EvidenceFooter items={[{ label: "Fixture", value: "真实业务语义" }, { label: "Floorplan", value: id }]} />}
        />;
      })}
    </div>}
  />,
};

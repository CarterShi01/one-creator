import type { Meta, StoryObj } from "@storybook/react-vite";
import { RefreshCw, Settings2, Trash2 } from "lucide-react";
import { useState } from "react";
import {
  Button,
  EmptyState,
  IconButton,
  PageScaffold,
  PageTabs,
  PageToolbar,
  NavigationTree,
  Dialog,
  SearchField,
  SectionHeader,
  Segment,
  StatusBadge,
} from ".";

const meta = {
  title: "Cockpit Design System/Architecture",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const tabs = [
  { key: "conversation", label: "对话" },
  { key: "automation", label: "自动化", badge: 2 },
  { key: "capabilities", label: "能力与连接" },
];

function PatternDemo() {
  const [tab, setTab] = useState("automation");
  const [segment, setSegment] = useState("all");
  return (
    <div style={{ minHeight: "100vh", padding: "32px clamp(24px, 4vw, 56px)", background: "var(--ui-canvas)" }}>
      <PageScaffold
        eyebrow="Cockpit / 助理"
        title="助理"
        description="页面身份、二级导航、工具栏和内容使用同一种稳定语法。"
        actions={<Button variant="primary">新建自动化</Button>}
      >
        <PageTabs items={tabs} selectedKey={tab} onSelectionChange={setTab} ariaLabel="助理子导航">
          <PageToolbar
            leading={<SearchField label="搜索自动化" placeholder="搜索自动化…" />}
            trailing={<><StatusBadge tone="warning">2 个待确认</StatusBadge><IconButton label="刷新"><RefreshCw size={15} aria-hidden="true" /></IconButton></>}
          />
          <SectionHeader
            eyebrow="Operations"
            title={tabs.find((item) => item.key === tab)?.label ?? tab}
            description="异常优先，常态资源保持低噪音。"
            actions={<Segment ariaLabel="运行状态" value={segment} onChange={setSegment} items={[{ key: "all", label: "全部" }, { key: "attention", label: "需关注" }]} />}
          />
          <EmptyState title="没有匹配结果" description="调整关键词，或清空筛选查看全部自动化。" action={<Button>清空筛选</Button>} />
        </PageTabs>
      </PageScaffold>
    </div>
  );
}

export const PagePattern: Story = { render: () => <PatternDemo /> };

export const Primitives: Story = {
  render: () => (
    <div style={{ display: "grid", gap: 24, minHeight: "100vh", alignContent: "start", padding: 40, background: "var(--ui-canvas)" }}>
      <section style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <Button variant="primary">保存更改</Button>
        <Button variant="secondary"><Settings2 size={15} aria-hidden="true" />设置</Button>
        <Button variant="quiet">取消</Button>
        <Button variant="danger"><Trash2 size={15} aria-hidden="true" />删除</Button>
        <IconButton label="刷新"><RefreshCw size={15} aria-hidden="true" /></IconButton>
      </section>
      <section style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <StatusBadge>未开始</StatusBadge>
        <StatusBadge tone="info">运行中</StatusBadge>
        <StatusBadge tone="success">正常</StatusBadge>
        <StatusBadge tone="warning">等待确认</StatusBadge>
        <StatusBadge tone="critical">来源延迟</StatusBadge>
      </section>
      <SearchField label="搜索资源" placeholder="搜索资源…" />
    </div>
  ),
};

function ComplexPatternDemo() {
  const [expanded, setExpanded] = useState(new Set(["space", "projects"]));
  const [selected, setSelected] = useState("cockpit");
  const [open, setOpen] = useState(false);
  return (
    <div style={{ display: "grid", gridTemplateColumns: "280px 1fr", gap: 32, minHeight: "100vh", padding: 40, background: "var(--ui-canvas)" }}>
      <aside style={{ padding: 12, border: "1px solid var(--ui-line)", borderRadius: 10, background: "var(--ui-surface)" }}>
        <NavigationTree ariaLabel="资源树示例" selectedId={selected} expandedIds={expanded} onExpandedChange={(keys) => setExpanded(new Set([...keys].map(String)))} items={[
          { id: "space", label: "空间", onAction: () => setSelected("space"), children: [
            { id: "projects", label: "项目", meta: 2, onAction: () => setSelected("projects"), children: [
              { id: "cockpit", label: "Cockpit 专业化", onAction: () => setSelected("cockpit") },
              { id: "runtime", label: "Runtime Plane", onAction: () => setSelected("runtime") },
            ] },
          ] },
        ]} />
      </aside>
      <main><SectionHeader eyebrow="Complex patterns" title="树与模态交互" description="复杂控件共享同一套键盘、焦点和状态语言。" actions={<Button variant="primary" onPress={() => setOpen(true)}>打开 Dialog</Button>} /></main>
      <Dialog isOpen={open} onOpenChange={setOpen} title="确认操作" description="Escape、遮罩与焦点归还由统一原语处理。" footer={(close) => <><Button onPress={close}>取消</Button><Button variant="primary" onPress={close}>确认</Button></>}>
        <p style={{ margin: 0, color: "var(--ui-muted)" }}>这里代表所有创建、编辑与确认流程。</p>
      </Dialog>
    </div>
  );
}

export const ComplexPatterns: Story = { render: () => <ComplexPatternDemo /> };

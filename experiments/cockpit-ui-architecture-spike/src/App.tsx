import {
  Activity,
  Bot,
  Boxes,
  BriefcaseBusiness,
  Check,
  ChevronRight,
  CircleAlert,
  Command,
  ExternalLink,
  FileCode2,
  FileText,
  Folder,
  FolderTree,
  Library,
  Moon,
  MoreHorizontal,
  Network,
  PanelTop,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Sun,
  TerminalSquare,
  Users,
  Wrench,
} from "lucide-react";
import {
  Button,
  Dialog,
  DialogTrigger,
  Heading,
  Input,
  Modal,
  ModalOverlay,
  SearchField,
  Tab,
  TabList,
  TabPanel,
  Tabs,
  Tree,
  TreeItem,
  TreeItemContent,
} from "react-aria-components";
import {
  Fragment,
  useEffect,
  useMemo,
  useState,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";

type PageKey = "today" | "assistant" | "workbench" | "space" | "knowledge" | "system";
type Theme = "light" | "dark";

type AppProps = {
  initialPage?: PageKey;
  initialTab?: string;
};

type PageDefinition = {
  label: string;
  title: string;
  description: string;
  tabs: Array<{ key: string; label: string }>;
  defaultTab: string;
  icon: typeof Sun;
};

const pages: Record<PageKey, PageDefinition> = {
  today: {
    label: "今日",
    title: "今日",
    description: "只处理现在需要你判断、确认或继续推进的事项。",
    tabs: [],
    defaultTab: "",
    icon: Sun,
  },
  assistant: {
    label: "助理",
    title: "助理",
    description: "与 Resident Hermes 协作，并管理自动化与能力依赖。",
    tabs: [
      { key: "conversation", label: "对话" },
      { key: "automation", label: "自动化" },
      { key: "capabilities", label: "能力与连接" },
    ],
    defaultTab: "automation",
    icon: Bot,
  },
  workbench: {
    label: "工作台",
    title: "工作台",
    description: "管理运行资源，并进入具体 Session、终端与文件现场。",
    tabs: [
      { key: "center", label: "运行中心" },
      { key: "execution", label: "执行台" },
    ],
    defaultTab: "execution",
    icon: BriefcaseBusiness,
  },
  space: {
    label: "空间",
    title: "空间",
    description: "在既有四个 Context 中浏览目标、项目、团队与基础设施。",
    tabs: [
      { key: "goals", label: "目标" },
      { key: "projects", label: "项目" },
      { key: "team", label: "团队" },
      { key: "infrastructure", label: "基础设施" },
    ],
    defaultTab: "projects",
    icon: Boxes,
  },
  knowledge: {
    label: "知识",
    title: "知识",
    description: "检索记忆与笔记，并在上下文中阅读完整内容。",
    tabs: [
      { key: "memory", label: "记忆" },
      { key: "notebook", label: "笔记" },
    ],
    defaultTab: "memory",
    icon: Library,
  },
  system: {
    label: "系统与设置",
    title: "系统与设置",
    description: "查看连接、文件、健康状态和系统架构。",
    tabs: [
      { key: "connections", label: "连接" },
      { key: "files", label: "文件" },
      { key: "health", label: "健康" },
      { key: "architecture", label: "系统架构" },
    ],
    defaultTab: "files",
    icon: Settings2,
  },
};

const reviewScenarios: Array<{ label: string; page: PageKey; tab: string }> = [
  { label: "标准页面", page: "assistant", tab: "automation" },
  { label: "Tree Browser", page: "system", tab: "files" },
  { label: "Embedded Workbench", page: "workbench", tab: "execution" },
];

const initialTabs: Record<PageKey, string> = Object.fromEntries(
  Object.entries(pages).map(([key, value]) => [key, value.defaultTab]),
) as Record<PageKey, string>;

function readPageFromUrl(): PageKey | null {
  const page = new URLSearchParams(window.location.search).get("surface");
  return page && page in pages ? (page as PageKey) : null;
}

function readTabFromUrl(page: PageKey): string | null {
  const tab = new URLSearchParams(window.location.search).get("tab");
  return tab && pages[page].tabs.some((item) => item.key === tab) ? tab : null;
}

function syncReviewUrl(page: PageKey, tab: string) {
  const url = new URL(window.location.href);
  url.searchParams.set("surface", page);
  if (tab) url.searchParams.set("tab", tab);
  else url.searchParams.delete("tab");
  window.history.replaceState({}, "", url);
}

export function App({ initialPage, initialTab }: AppProps) {
  const firstPage = initialPage ?? readPageFromUrl() ?? "assistant";
  const [page, setPage] = useState<PageKey>(firstPage);
  const [tabs, setTabs] = useState<Record<PageKey, string>>(() => ({
    ...initialTabs,
    [firstPage]: initialTab ?? readTabFromUrl(firstPage) ?? pages[firstPage].defaultTab,
  }));
  const [theme, setTheme] = useState<Theme>("light");
  const [announcement, setAnnouncement] = useState("隔离技术验证已载入。");

  const selectedTab = tabs[page];
  const definition = pages[page];

  useEffect(() => {
    document.documentElement.style.colorScheme = theme;
    const themeMeta = document.querySelector('meta[name="theme-color"]');
    themeMeta?.setAttribute("content", theme === "dark" ? "#0c1117" : "#f3f6f8");
  }, [theme]);

  function selectPage(nextPage: PageKey, nextTab = tabs[nextPage] || pages[nextPage].defaultTab) {
    setPage(nextPage);
    setTabs((current) => ({ ...current, [nextPage]: nextTab }));
    syncReviewUrl(nextPage, nextTab);
    setAnnouncement(`已打开${pages[nextPage].label}${nextTab ? ` · ${pages[nextPage].tabs.find((item) => item.key === nextTab)?.label}` : ""}。`);
  }

  function handleNav(event: ReactMouseEvent<HTMLAnchorElement>, nextPage: PageKey) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    selectPage(nextPage);
  }

  function selectTab(key: React.Key) {
    const nextTab = String(key);
    setTabs((current) => ({ ...current, [page]: nextTab }));
    syncReviewUrl(page, nextTab);
    setAnnouncement(`已切换到${definition.tabs.find((item) => item.key === nextTab)?.label}。`);
  }

  return (
    <div className="spike-root" data-theme={theme}>
      <a className="skip-link" href="#main-content">跳到主要内容</a>
      <aside className="review-bar" aria-label="隔离技术验证场景">
        <div className="review-identity">
          <span className="review-mark" aria-hidden="true" />
          <strong>RFC 技术验证</strong>
          <span>静态 fixture · 不连接生产</span>
        </div>
        <div className="review-switcher">
          {reviewScenarios.map((scenario) => (
            <Button
              key={scenario.label}
              className="review-button"
              data-active={page === scenario.page && selectedTab === scenario.tab}
              onPress={() => selectPage(scenario.page, scenario.tab)}
            >
              {scenario.label}
            </Button>
          ))}
        </div>
      </aside>

      <div className="product-shell">
        <aside className="primary-rail" aria-label="Cockpit 一级导航">
          <div className="brand-block">
            <div className="brand-symbol" aria-hidden="true"><span /></div>
            <div className="brand-copy">
              <strong>One Creator</strong>
              <span>Cockpit</span>
            </div>
          </div>

          <nav className="primary-navigation">
            {(Object.keys(pages) as PageKey[]).map((key) => {
              const item = pages[key];
              const Icon = item.icon;
              const href = `?surface=${key}${item.defaultTab ? `&tab=${item.defaultTab}` : ""}`;
              return (
                <a
                  key={key}
                  className="primary-link"
                  data-active={page === key}
                  href={href}
                  aria-label={item.label}
                  aria-current={page === key ? "page" : undefined}
                  onClick={(event) => handleNav(event, key)}
                >
                  <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
                  <span>{item.label}</span>
                  {page === key ? <span className="nav-signal" aria-hidden="true" /> : null}
                </a>
              );
            })}
          </nav>

          <div className="rail-status">
            <span className="status-dot status-dot--ok" aria-hidden="true" />
            <span>核心服务正常</span>
          </div>
        </aside>

        <section className="workspace">
          <nav className="global-bar" aria-label="全局工具">
            <CommandDialog />
            <div className="global-actions">
              <div className="observation-time">
                <span>最近观测</span>
                <time dateTime="2026-08-31T16:42:00+08:00">16:42</time>
              </div>
              <Button
                className="icon-button"
                aria-label={theme === "light" ? "切换到深色主题" : "切换到浅色主题"}
                onPress={() => {
                  const nextTheme = theme === "light" ? "dark" : "light";
                  setTheme(nextTheme);
                  setAnnouncement(`已切换到${nextTheme === "dark" ? "深色" : "浅色"}主题。`);
                }}
              >
                {theme === "light" ? <Moon size={17} aria-hidden="true" /> : <Sun size={17} aria-hidden="true" />}
              </Button>
            </div>
          </nav>

          <main id="main-content" className="page-canvas" tabIndex={-1}>
            <PageHeader page={page} definition={definition} onAnnounce={setAnnouncement} />

            {definition.tabs.length ? (
              <Tabs className="page-tabs-shell" selectedKey={selectedTab} onSelectionChange={selectTab}>
                <TabList className="page-tabs" aria-label={`${definition.label}子导航`}>
                  {definition.tabs.map((tab) => (
                    <Tab id={tab.key} key={tab.key} className="page-tab">
                      {tab.label}
                    </Tab>
                  ))}
                </TabList>
                {definition.tabs.map((tab) => (
                  <TabPanel id={tab.key} key={tab.key} className="page-panel">
                    <Surface page={page} tab={tab.key} onAnnounce={setAnnouncement} />
                  </TabPanel>
                ))}
              </Tabs>
            ) : (
              <Surface page={page} tab="" onAnnounce={setAnnouncement} />
            )}
          </main>
        </section>

        <nav className="mobile-navigation" aria-label="Cockpit 移动端一级导航">
          <MobileNavLink page="today" current={page} onNavigate={handleNav} icon={<Sun size={18} aria-hidden="true" />} />
          <MobileNavLink page="assistant" current={page} onNavigate={handleNav} icon={<Bot size={18} aria-hidden="true" />} />
          <MobileNavLink page="workbench" current={page} onNavigate={handleNav} icon={<BriefcaseBusiness size={18} aria-hidden="true" />} />
          <MobileNavLink page="system" current={page} onNavigate={handleNav} label="更多" icon={<MoreHorizontal size={18} aria-hidden="true" />} />
        </nav>
      </div>
      <p className="sr-only" aria-live="polite">{announcement}</p>
    </div>
  );
}

function MobileNavLink({
  page,
  current,
  icon,
  label,
  onNavigate,
}: {
  page: PageKey;
  current: PageKey;
  icon: ReactNode;
  label?: string;
  onNavigate: (event: ReactMouseEvent<HTMLAnchorElement>, page: PageKey) => void;
}) {
  const definition = pages[page];
  return (
    <a
      className="mobile-link"
      data-active={current === page}
      aria-current={current === page ? "page" : undefined}
      aria-label={label === "更多" ? "更多：空间、知识、系统与设置" : undefined}
      href={`?surface=${page}${definition.defaultTab ? `&tab=${definition.defaultTab}` : ""}`}
      onClick={(event) => onNavigate(event, page)}
    >
      {icon}
      <span>{label ?? definition.label}</span>
    </a>
  );
}

function PageHeader({
  page,
  definition,
  onAnnounce,
}: {
  page: PageKey;
  definition: PageDefinition;
  onAnnounce: (message: string) => void;
}) {
  return (
    <header className="page-header">
      <div className="page-heading">
        <span className="page-eyebrow">Cockpit / {definition.label}</span>
        <h1>{definition.title}</h1>
        <p>{definition.description}</p>
      </div>
      <div className="page-primary-action">
        {page === "assistant" ? <AutomationDialog /> : null}
        {page === "workbench" ? (
          <a className="button button--secondary" href="/omnigent-mock.html" target="_blank" rel="noreferrer">
            独立打开执行台 <ExternalLink size={15} aria-hidden="true" />
          </a>
        ) : null}
        {page === "system" ? (
          <Button className="button button--secondary" onPress={() => onAnnounce("系统状态已刷新。") }>
            <RefreshCw size={15} aria-hidden="true" /> 刷新状态
          </Button>
        ) : null}
      </div>
    </header>
  );
}

function CommandDialog() {
  return (
    <DialogTrigger>
      <Button className="command-trigger" aria-label="打开命令面板">
        <Search size={16} aria-hidden="true" />
        <span>搜索或跳转</span>
        <kbd>⌘&nbsp;K</kbd>
      </Button>
      <ModalOverlay className="modal-overlay" isDismissable>
        <Modal className="command-modal">
          <Dialog className="dialog command-dialog">
            {({ close }) => (
              <>
                <Heading slot="title">搜索或跳转</Heading>
                <SearchField className="search-field" aria-label="搜索命令">
                  <Search size={16} aria-hidden="true" />
                  <Input name="command-query" autoComplete="off" placeholder="搜索页面、项目或命令…" />
                </SearchField>
                <div className="command-results" role="list">
                  <button type="button" onClick={close}><BriefcaseBusiness size={16} aria-hidden="true" />打开执行台<span>工作台</span></button>
                  <button type="button" onClick={close}><FolderTree size={16} aria-hidden="true" />查看系统文件<span>系统与设置</span></button>
                  <button type="button" onClick={close}><Bot size={16} aria-hidden="true" />检查自动化<span>助理</span></button>
                </div>
                <Button className="button button--quiet command-close" onPress={close}>关闭</Button>
              </>
            )}
          </Dialog>
        </Modal>
      </ModalOverlay>
    </DialogTrigger>
  );
}

function AutomationDialog() {
  return (
    <DialogTrigger>
      <Button className="button button--primary"><Plus size={15} aria-hidden="true" />新建自动化</Button>
      <ModalOverlay className="modal-overlay" isDismissable>
        <Modal className="dialog-modal">
          <Dialog className="dialog">
            {({ close }) => (
              <>
                <div className="dialog-kicker"><Sparkles size={15} aria-hidden="true" />Automation Draft</div>
                <Heading slot="title">创建自动化</Heading>
                <p>技术验证只确认 Dialog 的层级、焦点与动作语言，不连接任何写入接口。</p>
                <div className="form-field">
                  <label htmlFor="automation-name">名称</label>
                  <input id="automation-name" name="automation-name" autoComplete="off" placeholder="例如：每日项目健康检查…" />
                  <span>正式实现将从现有 Contract 读取可用动作。</span>
                </div>
                <div className="dialog-actions">
                  <Button className="button button--quiet" onPress={close}>取消</Button>
                  <Button className="button button--primary" onPress={close}>保存草稿</Button>
                </div>
              </>
            )}
          </Dialog>
        </Modal>
      </ModalOverlay>
    </DialogTrigger>
  );
}

function Surface({ page, tab, onAnnounce }: { page: PageKey; tab: string; onAnnounce: (message: string) => void }) {
  if (page === "today") return <AttentionSurface onAnnounce={onAnnounce} />;
  if (page === "assistant" && tab === "automation") return <OperationsSurface onAnnounce={onAnnounce} />;
  if (page === "workbench" && tab === "execution") return <EmbeddedWorkbenchSurface onAnnounce={onAnnounce} />;
  if (page === "system" && (tab === "files" || tab === "architecture")) return <TreeBrowserSurface scope={tab} onAnnounce={onAnnounce} />;
  if (page === "space") return <TreeBrowserSurface scope={tab} onAnnounce={onAnnounce} />;
  if (page === "knowledge") return <TreeBrowserSurface scope={tab} onAnnounce={onAnnounce} />;
  if (page === "workbench" && tab === "center") return <RuntimeCenterSurface onAnnounce={onAnnounce} />;
  return <GenericSurface page={page} tab={tab} onAnnounce={onAnnounce} />;
}

function PageToolbar({
  query,
  onQueryChange,
  placeholder,
  trailing,
}: {
  query?: string;
  onQueryChange?: (value: string) => void;
  placeholder: string;
  trailing?: ReactNode;
}) {
  return (
    <div className="page-toolbar" aria-label="页面工具栏">
      <SearchField className="search-field toolbar-search" aria-label={placeholder} value={query} onChange={onQueryChange}>
        <Search size={15} aria-hidden="true" />
        <Input name="surface-search" autoComplete="off" placeholder={`${placeholder}…`} />
      </SearchField>
      <div className="toolbar-actions">
        <Button className="button button--quiet"><SlidersHorizontal size={15} aria-hidden="true" />筛选</Button>
        {trailing}
      </div>
    </div>
  );
}

function OperationsSurface({ onAnnounce }: { onAnnounce: (message: string) => void }) {
  const jobs = [
    { name: "项目健康巡检", owner: "Resident Hermes", schedule: "每天 09:00", state: "运行正常", tone: "ok", last: "8 分钟前" },
    { name: "知识归档", owner: "Notebook Steward", schedule: "每 6 小时", state: "等待确认", tone: "warning", last: "31 分钟前" },
    { name: "基础设施对账", owner: "Infra Observer", schedule: "每小时", state: "来源延迟", tone: "critical", last: "47 分钟前" },
    { name: "周报整理", owner: "Project Operator", schedule: "周五 18:00", state: "已排期", tone: "neutral", last: "2 天前" },
  ];
  return (
    <>
      <PageToolbar
        placeholder="搜索自动化"
        trailing={<Button className="icon-button" aria-label="刷新自动化" onPress={() => onAnnounce("自动化列表已刷新。") }><RefreshCw size={15} aria-hidden="true" /></Button>}
      />
      <section className="content-section" aria-labelledby="automation-heading">
        <div className="section-heading">
          <div><span className="section-kicker">Operations</span><h2 id="automation-heading">自动化运行</h2></div>
          <p>异常优先，常态资源保持低噪音。</p>
        </div>
        <div className="summary-line">
          <div><span className="status-dot status-dot--critical" aria-hidden="true" /><strong>1 个来源需要检查</strong><span>基础设施观测已超过预期时间</span></div>
          <button type="button" onClick={() => onAnnounce("已打开来源诊断。")}>查看诊断 <ChevronRight size={14} aria-hidden="true" /></button>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">自动化</th><th scope="col">负责人</th><th scope="col">计划</th><th scope="col">状态</th><th scope="col">最近运行</th><th scope="col"><span className="sr-only">操作</span></th></tr></thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.name}>
                  <th scope="row"><button type="button" className="row-link" onClick={() => onAnnounce(`已打开${job.name}详情。`)}>{job.name}</button></th>
                  <td>{job.owner}</td><td>{job.schedule}</td>
                  <td><span className={`status-badge status-badge--${job.tone}`}>{job.state}</span></td>
                  <td className="data-cell">{job.last}</td>
                  <td><Button className="icon-button icon-button--small" aria-label={`打开${job.name}操作`}><MoreHorizontal size={15} aria-hidden="true" /></Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

type TreeNodeModel = {
  id: string;
  label: string;
  kind: "root" | "folder" | "file" | "role" | "project";
  status?: "normal" | "attention" | "stale";
  meta: string;
  detail: string;
  children?: TreeNodeModel[];
};

const treeFixture: TreeNodeModel[] = [
  {
    id: "one-creator",
    label: "one-creator",
    kind: "root",
    meta: "Workspace",
    detail: "个人操作系统的权威工作空间。",
    children: [
      {
        id: "projects",
        label: "projects",
        kind: "folder",
        meta: "4 projects",
        detail: "项目声明与上下文入口。",
        children: [
          { id: "cockpit", label: "Cockpit 专业化", kind: "project", status: "attention", meta: "Review", detail: "当前 RFC 与隔离技术验证。" },
          { id: "runtime", label: "Runtime Plane", kind: "project", meta: "Active", detail: "Omnigent 执行平面与 Session 生命周期。" },
        ],
      },
      {
        id: "system",
        label: "system",
        kind: "folder",
        meta: "Architecture",
        detail: "系统设计、接口和运行边界。",
        children: [
          { id: "cockpit-doc", label: "cockpit.md", kind: "file", meta: "Interface", detail: "Cockpit 当前信息结构与产品合同。" },
          { id: "runtime-doc", label: "omnigent-runtime-plane-detailed-design.md", kind: "file", status: "stale", meta: "Runtime", detail: "执行台嵌入、认证和网络边界。" },
          { id: "rfc-doc", label: "cockpit-frontend-architecture-rfc.md", kind: "file", status: "attention", meta: "Proposed", detail: "本次等待 Review 的正式架构裁决。" },
        ],
      },
      {
        id: "team",
        label: "team",
        kind: "folder",
        meta: "3 roles",
        detail: "Role 声明与运行能力映射。",
        children: [
          { id: "founder", label: "Founder", kind: "role", meta: "Authority", detail: "产品与架构最终裁决。" },
          { id: "resident", label: "Resident Hermes", kind: "role", meta: "Resident", detail: "常驻事件循环、对话与自动化。" },
          { id: "operator", label: "Project Operator", kind: "role", meta: "Hand", detail: "项目执行与现场协调。" },
        ],
      },
    ],
  },
];

function filterTree(nodes: TreeNodeModel[], query: string): TreeNodeModel[] {
  const normalized = query.trim().toLocaleLowerCase("zh-CN");
  if (!normalized) return nodes;
  return nodes.flatMap((node) => {
    const children = filterTree(node.children ?? [], query);
    const matches = `${node.label} ${node.meta} ${node.detail}`.toLocaleLowerCase("zh-CN").includes(normalized);
    return matches || children.length ? [{ ...node, children }] : [];
  });
}

function flattenNodes(nodes: TreeNodeModel[]): TreeNodeModel[] {
  return nodes.flatMap((node) => [node, ...flattenNodes(node.children ?? [])]);
}

function TreeBrowserSurface({ scope, onAnnounce }: { scope: string; onAnnounce: (message: string) => void }) {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState("rfc-doc");
  const [mobileDetailOpen, setMobileDetailOpen] = useState(false);
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(() => new Set(["one-creator", "projects", "system"]));
  const filtered = useMemo(() => filterTree(treeFixture, query), [query]);
  const allNodes = useMemo(() => flattenNodes(treeFixture), []);
  const visibleKeys = useMemo(() => flattenNodes(filtered).map((node) => node.id), [filtered]);
  const selected = allNodes.find((node) => node.id === selectedId) ?? allNodes[0];

  useEffect(() => {
    if (query) setExpandedKeys(new Set(visibleKeys));
  }, [query, visibleKeys]);

  const scopeLabel = scope === "architecture" ? "系统架构" : scope === "team" ? "团队" : scope === "projects" ? "项目" : "文件";

  return (
    <>
      <PageToolbar
        query={query}
        onQueryChange={setQuery}
        placeholder={`搜索${scopeLabel}`}
        trailing={<span className="toolbar-count">{visibleKeys.length} 个节点</span>}
      />
      <section className="tree-browser" data-mobile-detail={mobileDetailOpen} aria-label={`${scopeLabel}树形浏览器`}>
        <div className="tree-pane">
          <div className="pane-heading">
            <div><span className="section-kicker">Hierarchy</span><h2>{scopeLabel}</h2></div>
            <Button className="icon-button icon-button--small" aria-label="树形浏览选项"><MoreHorizontal size={15} aria-hidden="true" /></Button>
          </div>
          {filtered.length ? (
            <Tree
              aria-label={`${scopeLabel}层级`}
              className="resource-tree"
              selectionMode="single"
              keyboardNavigationBehavior="tab"
              expandedKeys={expandedKeys}
              onExpandedChange={(keys) => setExpandedKeys(new Set(Array.from(keys, String)))}
              selectedKeys={new Set([selectedId])}
              onSelectionChange={(keys) => {
                if (keys === "all") return;
                const next = Array.from(keys, String)[0];
                if (next) {
                  setSelectedId(next);
                  setMobileDetailOpen(true);
                  onAnnounce(`已选择${allNodes.find((node) => node.id === next)?.label ?? next}。`);
                }
              }}
              onAction={(key) => setSelectedId(String(key))}
            >
              {filtered.map((node) => <OcTreeItem key={node.id} node={node} query={query} onOpen={(id) => {
                setSelectedId(id);
                setMobileDetailOpen(true);
              }} />)}
            </Tree>
          ) : (
            <div className="empty-state"><Search size={20} aria-hidden="true" /><strong>没有匹配节点</strong><span>调整关键词，或清空搜索查看完整层级。</span><Button className="button button--secondary" onPress={() => setQuery("")}>清空搜索</Button></div>
          )}
        </div>
        <article className="detail-pane" aria-labelledby="selected-node-title">
          <Button className="mobile-detail-back" onPress={() => setMobileDetailOpen(false)}>
            <ChevronRight size={14} aria-hidden="true" />返回{scopeLabel}层级
          </Button>
          <div className="detail-breadcrumb"><span>one-creator</span><ChevronRight size={13} aria-hidden="true" /><span>{selected.meta}</span></div>
          <div className="detail-title-row">
            <div className={`node-icon node-icon--${selected.kind}`}><NodeKindIcon kind={selected.kind} /></div>
            <div><span className="section-kicker">{selected.kind}</span><h2 id="selected-node-title">{selected.label}</h2></div>
          </div>
          <p className="detail-lead">{selected.detail}</p>
          <dl className="definition-list">
            <div><dt>引用</dt><dd className="data-cell">oc://{selected.id}</dd></div>
            <div><dt>类型</dt><dd>{selected.kind}</dd></div>
            <div><dt>状态</dt><dd><span className={`status-badge status-badge--${selected.status === "attention" ? "warning" : selected.status === "stale" ? "critical" : "ok"}`}>{selected.status === "attention" ? "等待 Review" : selected.status === "stale" ? "需要复核" : "正常"}</span></dd></div>
            <div><dt>最近观测</dt><dd className="data-cell">2026-08-31 16:42</dd></div>
          </dl>
          <div className="detail-actions">
            <Button className="button button--primary" onPress={() => onAnnounce(`已打开${selected.label}。`)}>打开内容</Button>
            <Button className="button button--secondary">复制引用</Button>
          </div>
        </article>
      </section>
    </>
  );
}

function OcTreeItem({ node, query, onOpen }: { node: TreeNodeModel; query: string; onOpen: (id: string) => void }) {
  return (
    <TreeItem id={node.id} textValue={node.label} className="tree-item">
      <TreeItemContent>
        {({ isExpanded, hasChildItems }) => (
          <div className="tree-item-content">
            {hasChildItems ? (
              <Button slot="chevron" className="tree-chevron" aria-label={isExpanded ? "折叠" : "展开"}>
                <ChevronRight size={14} aria-hidden="true" />
              </Button>
            ) : <span className="tree-chevron-placeholder" aria-hidden="true" />}
            <span className={`node-icon node-icon--${node.kind}`}><NodeKindIcon kind={node.kind} /></span>
            <span className="tree-node-label"><Highlight text={node.label} query={query} /></span>
            <span className="tree-node-meta">{node.meta}</span>
            {node.status ? <span className={`tree-status tree-status--${node.status}`} aria-label={node.status === "attention" ? "等待 Review" : "需要复核"} /> : null}
            <Button className="icon-button icon-button--small tree-row-action" aria-label={`打开${node.label}`} onPress={() => onOpen(node.id)}>
              <ChevronRight size={14} aria-hidden="true" />
            </Button>
          </div>
        )}
      </TreeItemContent>
      {node.children?.map((child) => <OcTreeItem key={child.id} node={child} query={query} onOpen={onOpen} />)}
    </TreeItem>
  );
}

function Highlight({ text, query }: { text: string; query: string }) {
  const normalized = query.trim().toLocaleLowerCase("zh-CN");
  if (!normalized) return text;
  const index = text.toLocaleLowerCase("zh-CN").indexOf(normalized);
  if (index < 0) return text;
  return <>{text.slice(0, index)}<mark>{text.slice(index, index + query.trim().length)}</mark>{text.slice(index + query.trim().length)}</>;
}

function NodeKindIcon({ kind }: { kind: TreeNodeModel["kind"] }) {
  if (kind === "file") return <FileText size={15} aria-hidden="true" />;
  if (kind === "role") return <Users size={15} aria-hidden="true" />;
  if (kind === "project") return <BriefcaseBusiness size={15} aria-hidden="true" />;
  if (kind === "root") return <Network size={15} aria-hidden="true" />;
  return <Folder size={15} aria-hidden="true" />;
}

function EmbeddedWorkbenchSurface({ onAnnounce }: { onAnnounce: (message: string) => void }) {
  const [loaded, setLoaded] = useState(false);
  return (
    <section className="workbench-surface" aria-labelledby="workbench-frame-title">
      <div className="workbench-toolbar">
        <div className="provider-identity">
          <div className="provider-icon"><TerminalSquare size={16} aria-hidden="true" /></div>
          <div><span>Omnigent Provider</span><strong id="workbench-frame-title">Session · cockpit-rfc-review</strong></div>
        </div>
        <div className="provider-state" aria-live="polite">
          <span className={`status-dot ${loaded ? "status-dot--ok" : "status-dot--pending"}`} aria-hidden="true" />
          {loaded ? "Provider 页面已载入" : "正在连接 Provider…"}
        </div>
        <div className="workbench-actions">
          <Button className="icon-button icon-button--small" aria-label="重新载入执行台" onPress={() => {
            setLoaded(false);
            onAnnounce("正在重新载入执行台 Provider 页面。");
            const frame = document.getElementById("omnigent-frame") as HTMLIFrameElement | null;
            if (frame) frame.src = frame.src;
          }}><RefreshCw size={15} aria-hidden="true" /></Button>
          <a className="button button--quiet button--small" href="/omnigent-mock.html" target="_blank" rel="noreferrer">独立打开<ExternalLink size={13} aria-hidden="true" /></a>
        </div>
      </div>
      <p id="provider-boundary-note" className="provider-boundary-note">
        布局 Mock：验证宿主层级、焦点入口和 fallback；不代表真实 Terminal、认证或 WebSocket 已通过。
      </p>
      <iframe
        id="omnigent-frame"
        className="workbench-frame"
        src="/omnigent-mock.html"
        title="Omnigent 执行台布局 Mock"
        aria-describedby="provider-boundary-note"
        referrerPolicy="no-referrer"
        sandbox="allow-same-origin"
        onLoad={() => setLoaded(true)}
      />
    </section>
  );
}

function AttentionSurface({ onAnnounce }: { onAnnounce: (message: string) => void }) {
  const items = [
    { title: "确认 Cockpit 前端架构 RFC", detail: "Review 技术路线、Tree 与 Embedded Workbench 边界。", meta: "当前主线", icon: ShieldCheck },
    { title: "处理基础设施观测延迟", detail: "Infra Observer 已超过 45 分钟没有更新。", meta: "需要判断", icon: CircleAlert },
    { title: "检查知识归档候选", detail: "3 条长期记忆等待确认。", meta: "可稍后", icon: Library },
  ];
  return (
    <>
      <PageToolbar placeholder="搜索今日事项" trailing={<span className="toolbar-count">3 个待处理</span>} />
      <section className="attention-layout" aria-labelledby="attention-title">
        <div className="focus-brief"><span>Focus</span><h2 id="attention-title">先完成架构 Review</h2><p>批准技术路线后，再制定覆盖全部导航 Tab 的详细实施计划。</p></div>
        <div className="attention-list">
          {items.map((item, index) => {
            const Icon = item.icon;
            return <button type="button" key={item.title} onClick={() => onAnnounce(`已打开${item.title}。`)}><span className="queue-index">0{index + 1}</span><Icon size={17} aria-hidden="true" /><span><strong>{item.title}</strong><small>{item.detail}</small></span><em>{item.meta}</em><ChevronRight size={15} aria-hidden="true" /></button>;
          })}
        </div>
      </section>
    </>
  );
}

function RuntimeCenterSurface({ onAnnounce }: { onAnnounce: (message: string) => void }) {
  return (
    <>
      <PageToolbar placeholder="搜索运行资源" trailing={<Button className="button button--secondary" onPress={() => onAnnounce("运行资源已刷新。") }><RefreshCw size={14} aria-hidden="true" />刷新</Button>} />
      <section className="metric-grid" aria-label="运行资源摘要">
        <Metric label="Active Sessions" value="7" note="2 个正在执行" />
        <Metric label="Available Hosts" value="3 / 3" note="全部可调度" />
        <Metric label="Queued Tasks" value="4" note="最长等待 6 分钟" tone="warning" />
      </section>
    </>
  );
}

function Metric({ label, value, note, tone }: { label: string; value: string; note: string; tone?: "warning" }) {
  return <article className="metric"><span>{label}</span><strong className="data-cell">{value}</strong><small data-tone={tone}>{note}</small></article>;
}

function GenericSurface({ page, tab, onAnnounce }: { page: PageKey; tab: string; onAnnounce: (message: string) => void }) {
  const tabLabel = pages[page].tabs.find((item) => item.key === tab)?.label ?? pages[page].label;
  return (
    <>
      <PageToolbar placeholder={`搜索${tabLabel}`} trailing={<Button className="button button--secondary" onPress={() => onAnnounce(`${tabLabel}已刷新。`) }><RefreshCw size={14} aria-hidden="true" />刷新</Button>} />
      <section className="generic-surface">
        <div className="generic-icon"><PanelTop size={21} aria-hidden="true" /></div>
        <span className="section-kicker">Shared Page Pattern</span>
        <h2>{tabLabel}</h2>
        <p>该入口用于验证现有导航和统一页面骨架；本次 Spike 不设计这个业务面的最终内容。</p>
        <div className="generic-checks"><span><Check size={14} aria-hidden="true" />页面身份稳定</span><span><Check size={14} aria-hidden="true" />子 Tab 层级稳定</span><span><Check size={14} aria-hidden="true" />Toolbar 语义稳定</span></div>
      </section>
    </>
  );
}

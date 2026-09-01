import {
  Button,
  Drawer,
  DrawerContent,
  DrawerContentBody,
  DrawerPanelContent,
  Label,
  Page,
  SearchInput,
  Tab,
  Tabs,
  TreeView,
  type TreeViewDataItem,
} from "@patternfly/react-core";
import {
  intentNodes,
  memoryDocs,
  project,
  resourceTree,
  stateLabel,
  tabItems,
  tasks,
  type ProjectTab,
  type TaskFixture,
  type TaskState,
} from "../shared/fixture";
import { usePocRoute } from "../shared/route";

const treeData: TreeViewDataItem[] = resourceTree.map((node) => ({
  id: node.id,
  name: node.label,
  defaultExpanded: node.id === "projects",
  children: node.children?.map((child) => ({
    id: child.id,
    name: child.label,
    defaultExpanded: child.id === "group-growth",
    children: child.children?.map((leaf) => ({ id: leaf.id, name: leaf.label })),
  })),
}));

function GlobalNav() {
  const items = [
    ["TD", "Today"],
    ["AI", "Assistant"],
    ["WB", "Workbench"],
    ["SP", "Space"],
    ["KN", "Knowledge"],
    ["SY", "System"],
  ];
  return (
    <nav className="oc-global-nav" aria-label="全局导航">
      <div className="oc-brand" aria-label="One Creator">OC</div>
      {items.map(([code, label]) => (
        <button className="oc-global-item" aria-current={label === "Space" ? "page" : undefined} key={label}>
          <span>{code}</span><small>{label}</small>
        </button>
      ))}
      <div className="oc-global-spacer" />
      <button className="oc-global-item oc-global-more"><span>•••</span><small>More</small></button>
    </nav>
  );
}

function ContextNav({ close }: { close: () => void }) {
  const active = [treeData[1], treeData[1].children![0], treeData[1].children![0].children![0]];
  return (
    <aside className="oc-context-nav" aria-label="Space 资源导航">
      <div className="oc-context-head">
        <div><h2>Space</h2><p>目标 · 项目 · 团队 · 基础设施</p></div>
        <button className="oc-context-collapse" onClick={close} aria-label="收起资源导航">‹</button>
      </div>
      <div className="oc-context-body">
        <SearchInput aria-label="搜索 Space 资源" placeholder="搜索资源" />
        <TreeView
          aria-label="Space 资源树"
          className="pf-poc-tree"
          data={treeData}
          activeItems={active}
          defaultAllExpanded={false}
          hasGuides
          variant="compactNoBackground"
          compareItems={(a, b) => a.id === b.id}
          onSelect={(_event, item) => {
            if (item.id === "algorithm_practice") window.scrollTo({ top: 0, behavior: "smooth" });
          }}
        />
      </div>
    </aside>
  );
}

function ContextTrace() {
  return (
    <nav className="oc-trace" aria-label="当前上下文路径">
      {[
        ["Cockpit", false], ["Space", false], ["Project", false], ["algorithm_practice", true],
      ].map(([label, current]) => (
        <button className="oc-trace-dot" data-current={String(current)} aria-label={String(label)} key={String(label)}>
          <span>{label}</span>
        </button>
      ))}
    </nav>
  );
}

function JudgementHeader() {
  return (
    <>
      <div className="oc-object-identity">
        <div>
          <span className="oc-eyebrow">Project · active · 认知成长</span>
          <h1>{project.title}</h1>
          <p>{project.description}</p>
        </div>
        <Label color="teal" isCompact>canonical project</Label>
      </div>
      <section className="oc-judgement" aria-label="项目裁决摘要">
        <div><span className="oc-eyebrow">Goal</span><strong>{project.goal}</strong></div>
        <div><span className="oc-eyebrow">Gap</span><strong className="oc-gap">{project.gap}</strong></div>
        <div><span className="oc-eyebrow">Next</span><p className="oc-next">{project.next}</p></div>
      </section>
    </>
  );
}

function Overview() {
  return (
    <div className="oc-material" data-testid="overview-material">
      <div className="oc-section-head"><div><h2>项目态势</h2><p>用于判断，不复述项目档案。</p></div></div>
      <dl className="oc-metric-row">
        <div><dt>开放任务</dt><dd>3</dd></div><div><dt>运行中</dt><dd>1</dd></div>
        <div><dt>未知前提</dt><dd>1</dd></div><div><dt>证据文档</dt><dd>3</dd></div>
      </dl>
      <div className="oc-overview-grid">
        <section className="oc-quiet-surface"><h3>当前阻力</h3><p>{project.gap}</p></section>
        <section className="oc-quiet-surface"><h3>下一裁决</h3><p>{project.next}</p></section>
      </div>
      <div className="oc-evidence oc-mono">truth · {project.truth}</div>
    </div>
  );
}

function Intent() {
  return (
    <div className="oc-material" data-testid="intent-material">
      <div className="oc-section-head"><div><h2>意图树</h2><p>Intent → Constraint / Assumption → Evidence</p></div></div>
      <ol className="oc-intent-list">
        {intentNodes.map((node) => (
          <li key={node.title} style={{ "--depth": node.depth } as React.CSSProperties}>
            <span className="oc-eyebrow">{node.kind} · {node.state}</span><strong>{node.title}</strong>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Memory() {
  return (
    <div className="oc-material" data-testid="memory-material">
      <div className="oc-section-head"><div><h2>项目记忆</h2><p>由 Cockpit 管理的项目语义；文件仍是事实源。</p></div></div>
      <ul className="oc-memory-list">
        {memoryDocs.map((doc) => <li key={doc.id}><strong>{doc.title}</strong><br /><small>{doc.meta}</small></li>)}
      </ul>
      <div className="oc-evidence oc-mono">authority · Files / repo remain canonical</div>
    </div>
  );
}

function StateLabel({ state }: { state: TaskState }) {
  const color = state === "blocked" ? "red" : state === "running" ? "teal" : state === "done" ? "green" : "grey";
  return <Label color={color} isCompact>{stateLabel[state]}</Label>;
}

function TaskBoard({ openTask }: { openTask: (id: string) => void }) {
  const states: TaskState[] = ["ready", "running", "blocked", "done"];
  return (
    <>
      <div className="oc-task-board" aria-label="任务状态看板">
        {states.map((state) => (
          <section className="oc-task-column" data-state={state} key={state}>
            <div className="oc-task-column-head"><span>{stateLabel[state]}</span><span>{tasks.filter((task) => task.state === state).length}</span></div>
            {tasks.filter((task) => task.state === state).map((task) => (
              <button className="oc-task-card" onClick={() => openTask(task.id)} key={task.id}>
                <strong>{task.title}</strong><small>#{task.id} · {task.owner}<br />{task.updated}</small>
              </button>
            ))}
          </section>
        ))}
      </div>
      <div className="oc-task-list" aria-label="移动任务列表">
        {tasks.map((task) => (
          <button onClick={() => openTask(task.id)} key={task.id}>
            <span className="oc-state-dot" data-state={task.state} /><span><strong>{task.title}</strong><br /><small>#{task.id} · {task.owner}</small></span><span aria-hidden>›</span>
          </button>
        ))}
      </div>
    </>
  );
}

function TaskDetail({ task, close }: { task: TaskFixture; close: () => void }) {
  return (
    <div className="oc-task-detail" id="pf-task-detail" tabIndex={-1} data-testid="task-detail">
      <div><Button variant="link" isInline onClick={close}>← 返回任务</Button></div>
      <div><span className="oc-eyebrow">Task #{task.id}</span><h2>{task.title}</h2></div>
      <StateLabel state={task.state} />
      <p>{task.description}</p>
      <dl className="oc-detail-grid">
        <div><dt>Owner</dt><dd>{task.owner}</dd></div><div><dt>Updated</dt><dd>{task.updated}</dd></div>
        <div><dt>Depends on</dt><dd>{task.dependsOn.length ? task.dependsOn.map((id) => `#${id}`).join(", ") : "—"}</dd></div>
        <div><dt>Authority</dt><dd>task://algorithm_practice/{task.id}</dd></div>
      </dl>
      {task.attempt && <div className="oc-attempt"><strong>Attempt 正在运行</strong><span>{task.attempt.id}<br />{task.attempt.runner}<br />{task.attempt.session}</span></div>}
      <Button variant="primary">开始新 Attempt</Button>
    </div>
  );
}

function Work({ selectedTask, setTask }: { selectedTask?: TaskFixture; setTask: (id: string | null) => void }) {
  const panel = selectedTask ? (
    <DrawerPanelContent
      className="pf-poc-drawer-panel"
      isResizable
      defaultSize="420px"
      minSize="320px"
      maxSize="620px"
      focusTrap={{ enabled: true, elementToFocusOnExpand: "#pf-task-detail", "aria-labelledby": "pf-task-detail" }}
    >
      <TaskDetail task={selectedTask} close={() => setTask(null)} />
    </DrawerPanelContent>
  ) : null;
  return (
    <div className="oc-material pf-work-material" data-testid="work-material">
      <Drawer isExpanded={Boolean(selectedTask)} isInline position="end">
        <DrawerContent panelContent={panel}>
          <DrawerContentBody>
            <div className="oc-section-head"><div><h2>工作板</h2><p>Project Task → Attempt → Session</p></div><Button variant="secondary" size="sm">新建任务</Button></div>
            <TaskBoard openTask={setTask} />
          </DrawerContentBody>
        </DrawerContent>
      </Drawer>
    </div>
  );
}

function Material({ tab, task, setTask }: { tab: ProjectTab; task: string; setTask: (id: string | null) => void }) {
  const selectedTask = tasks.find((item) => item.id === task);
  if (tab === "overview") return <Overview />;
  if (tab === "intent") return <Intent />;
  if (tab === "memory") return <Memory />;
  return <Work selectedTask={selectedTask} setTask={setTask} />;
}

export function PatternFlyPoc() {
  const route = usePocRoute();
  return (
    <Page className="oc-poc pf-poc-page" mainComponent="div" sidebar={null}>
      <div className="oc-shell-grid" data-context={route.contextOpen ? "open" : "closed"}>
        <GlobalNav />
        <ContextNav close={() => route.setContextOpen(false)} />
        <ContextTrace />
        <main className="oc-workspace" aria-label="项目工作区">
          <div className="oc-workspace-inner">
            <div className="oc-mobile-appbar">
              <button aria-label={route.task ? "返回任务列表" : "打开导航"} onClick={() => route.task ? route.setTask(null) : undefined}>‹</button>
              <strong>{route.task ? `Task #${route.task}` : project.title}</strong><button aria-label="更多操作">•••</button>
            </div>
            <div className="oc-breadcrumb-row"><span>Cockpit</span><span>›</span><span>Space</span><span>›</span><span>Project</span><span>›</span><strong>algorithm_practice</strong></div>
            <JudgementHeader />
            <Tabs
              className="pf-poc-tabs"
              activeKey={route.tab}
              onSelect={(_event, key) => route.setTab(key as ProjectTab)}
              aria-label="项目视图"
            >
              {tabItems.map((item) => (
                <Tab eventKey={item.key} title={<span>{item.label}{item.badge ? <small className="pf-poc-tab-count">{item.badge}</small> : null}</span>} key={item.key} />
              ))}
            </Tabs>
            <Material tab={route.tab} task={route.task} setTask={route.setTask} />
          </div>
        </main>
      </div>
    </Page>
  );
}

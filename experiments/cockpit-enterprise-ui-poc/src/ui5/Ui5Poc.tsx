import {
  Button,
  FlexibleColumnLayout,
  ObjectPage,
  ObjectPageHeader,
  ObjectPageSection,
  ObjectPageTitle,
  Title,
  Tree,
  TreeItem,
} from "@ui5/webcomponents-react";
import {
  intentNodes,
  memoryDocs,
  project,
  resourceTree,
  stateLabel,
  tasks,
  type ProjectTab,
  type TaskFixture,
  type TaskState,
} from "../shared/fixture";
import { usePocRoute } from "../shared/route";

function GlobalNav() {
  const items = [["TD", "Today"], ["AI", "Assistant"], ["WB", "Workbench"], ["SP", "Space"], ["KN", "Knowledge"], ["SY", "System"]];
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
  return (
    <aside className="oc-context-nav" aria-label="Space 资源导航">
      <div className="oc-context-head">
        <div><h2>Space</h2><p>目标 · 项目 · 团队 · 基础设施</p></div>
        <button className="oc-context-collapse" onClick={close} aria-label="收起资源导航">‹</button>
      </div>
      <div className="oc-context-body">
        <div className="ui5-search-proxy"><span aria-hidden>⌕</span><input aria-label="搜索 Space 资源" placeholder="搜索资源" /></div>
        <Tree accessibleName="Space 资源树" className="ui5-poc-tree">
          {resourceTree.map((node) => (
            <TreeItem text={node.label} expanded={node.id === "projects"} key={node.id}>
              {node.children?.map((child) => (
                <TreeItem text={child.label} expanded={child.id === "group-growth"} key={child.id}>
                  {child.children?.map((leaf) => <TreeItem text={leaf.label} navigated={leaf.id === "algorithm_practice"} key={leaf.id} />)}
                </TreeItem>
              ))}
            </TreeItem>
          ))}
        </Tree>
      </div>
    </aside>
  );
}

function ContextTrace() {
  return (
    <nav className="oc-trace" aria-label="当前上下文路径">
      {["Cockpit", "Space", "Project", "algorithm_practice"].map((label) => (
        <button className="oc-trace-dot" data-current={String(label === "algorithm_practice")} aria-label={label} key={label}><span>{label}</span></button>
      ))}
    </nav>
  );
}

function JudgementHeader() {
  return (
    <section className="oc-judgement ui5-judgement" aria-label="项目裁决摘要">
      <div><span className="oc-eyebrow">Goal</span><strong>{project.goal}</strong></div>
      <div><span className="oc-eyebrow">Gap</span><strong className="oc-gap">{project.gap}</strong></div>
      <div><span className="oc-eyebrow">Next</span><p className="oc-next">{project.next}</p></div>
    </section>
  );
}

function Overview() {
  return (
    <div className="ui5-section-material" data-testid="overview-material">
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
    <div className="ui5-section-material" data-testid="intent-material">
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
    <div className="ui5-section-material" data-testid="memory-material">
      <div className="oc-section-head"><div><h2>项目记忆</h2><p>由 Cockpit 管理的项目语义；文件仍是事实源。</p></div></div>
      <ul className="oc-memory-list">{memoryDocs.map((doc) => <li key={doc.id}><strong>{doc.title}</strong><br /><small>{doc.meta}</small></li>)}</ul>
      <div className="oc-evidence oc-mono">authority · Files / repo remain canonical</div>
    </div>
  );
}

function StatePill({ state }: { state: TaskState }) {
  return <span className="ui5-state-pill" data-state={state}>{stateLabel[state]}</span>;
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
              <button className="oc-task-card" onClick={() => openTask(task.id)} key={task.id}><strong>{task.title}</strong><small>#{task.id} · {task.owner}<br />{task.updated}</small></button>
            ))}
          </section>
        ))}
      </div>
      <div className="oc-task-list" aria-label="移动任务列表">
        {tasks.map((task) => (
          <button onClick={() => openTask(task.id)} key={task.id}><span className="oc-state-dot" data-state={task.state} /><span><strong>{task.title}</strong><br /><small>#{task.id} · {task.owner}</small></span><span aria-hidden>›</span></button>
        ))}
      </div>
    </>
  );
}

function TaskDetail({ task, close }: { task: TaskFixture; close: () => void }) {
  return (
    <div className="oc-task-detail ui5-task-detail" data-testid="task-detail">
      <div><Button design="Transparent" onClick={close}>← 返回任务</Button></div>
      <div><span className="oc-eyebrow">Task #{task.id}</span><h2>{task.title}</h2></div>
      <StatePill state={task.state} />
      <p>{task.description}</p>
      <dl className="oc-detail-grid">
        <div><dt>Owner</dt><dd>{task.owner}</dd></div><div><dt>Updated</dt><dd>{task.updated}</dd></div>
        <div><dt>Depends on</dt><dd>{task.dependsOn.length ? task.dependsOn.map((id) => `#${id}`).join(", ") : "—"}</dd></div>
        <div><dt>Authority</dt><dd>task://algorithm_practice/{task.id}</dd></div>
      </dl>
      {task.attempt && <div className="oc-attempt"><strong>Attempt 正在运行</strong><span>{task.attempt.id}<br />{task.attempt.runner}<br />{task.attempt.session}</span></div>}
      <Button design="Emphasized">开始新 Attempt</Button>
    </div>
  );
}

function Work({ selectedTask, setTask }: { selectedTask?: TaskFixture; setTask: (id: string | null) => void }) {
  const board = (
    <div className="ui5-work-column">
      <div className="oc-section-head"><div><h2>工作板</h2><p>Project Task → Attempt → Session</p></div><Button design="Default">新建任务</Button></div>
      <TaskBoard openTask={setTask} />
    </div>
  );
  return (
    <div className="ui5-section-material ui5-work-material" data-testid="work-material">
      <FlexibleColumnLayout
        className="ui5-fcl"
        layout={selectedTask ? "TwoColumnsMidExpanded" : "OneColumn"}
        startColumn={board}
        midColumn={selectedTask ? <div className="ui5-detail-column"><TaskDetail task={selectedTask} close={() => setTask(null)} /></div> : <div />}
        accessibilityAttributes={{ startColumn: { role: "main", name: "项目任务" }, midColumn: { role: "complementary", name: "任务详情" } }}
      />
    </div>
  );
}

export function Ui5Poc() {
  const route = usePocRoute();
  const selectedTask = tasks.find((task) => task.id === route.task);
  const setSection = (next: string) => {
    if (["overview", "intent", "memory", "work"].includes(next)) route.setTab(next as ProjectTab);
  };
  return (
    <div className="oc-poc ui5-poc-page">
      <div className="oc-shell-grid" data-context={route.contextOpen ? "open" : "closed"}>
        <GlobalNav />
        <ContextNav close={() => route.setContextOpen(false)} />
        <ContextTrace />
        <main className="oc-workspace ui5-workspace" aria-label="项目工作区">
          <div className="oc-mobile-appbar ui5-mobile-appbar">
            <button aria-label={route.task ? "返回任务列表" : "打开导航"} onClick={() => route.task ? route.setTask(null) : undefined}>‹</button>
            <strong>{route.task ? `Task #${route.task}` : project.title}</strong><button aria-label="更多操作">•••</button>
          </div>
          <ObjectPage
            className="ui5-object-page"
            mode="IconTabBar"
            selectedSectionId={route.tab}
            hidePinButton
            preserveHeaderStateOnClick
            onBeforeNavigate={(event) => { event.preventDefault(); setSection(event.detail.sectionId); }}
            titleArea={
              <ObjectPageTitle
                breadcrumbs={<div className="oc-breadcrumb-row"><span>Cockpit</span><span>›</span><span>Space</span><span>›</span><span>Project</span><span>›</span><strong>algorithm_practice</strong></div>}
                header={<Title level="H1">{project.title}</Title>}
                subHeader={<span className="ui5-subheader">Project · active · 认知成长</span>}
                actionsBar={<div className="ui5-title-actions"><span>canonical project</span></div>}
                expandedContent={<p className="ui5-project-description">{project.description}</p>}
              />
            }
            headerArea={<ObjectPageHeader><JudgementHeader /></ObjectPageHeader>}
          >
            <ObjectPageSection id="overview" titleText="概览" fitContent><Overview /></ObjectPageSection>
            <ObjectPageSection id="intent" titleText="意图 · 1" fitContent><Intent /></ObjectPageSection>
            <ObjectPageSection id="memory" titleText="记忆 · 3" fitContent><Memory /></ObjectPageSection>
            <ObjectPageSection id="work" titleText="任务 · 4" fitContent><Work selectedTask={selectedTask} setTask={route.setTask} /></ObjectPageSection>
          </ObjectPage>
        </main>
      </div>
    </div>
  );
}

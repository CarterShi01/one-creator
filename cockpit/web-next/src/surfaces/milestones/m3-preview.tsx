import { F0ContextShell, F2ObjectWorkspace } from "@/floorplans";
import { AccessibleIndex, ContextTrace, EvidenceFooter, IdentityJudgementBand } from "@/ui";
import "./m3-preview.css";

const destinations = [
  ["today", "今日", "/"],
  ["assistant", "助理", "/?v=assistant"],
  ["workbench", "工作台", "/?v=workbench"],
  ["space", "空间", "/?v=map&kind=projects"],
  ["knowledge", "知识", "/?v=memory"],
  ["system", "系统", "/?v=onboarding"],
] as const;

export function M3FloorplanPreview() {
  return (
    <F0ContextShell
      label="Cockpit Next M3 Floorplan 预览"
      globalNav={<div className="oc-m3-global-nav">
        <a className="oc-m3-global-nav__mark" href="/" aria-label="返回里程碑首页">OC</a>
        {destinations.map(([id, label, href]) => <a key={id} href={href} aria-current={id === "space" ? "page" : undefined}><span>{label.slice(0, 1)}</span><small>{label}</small></a>)}
      </div>}
      contextNav={<div className="oc-m3-context-nav">
        <header><span>SPACE / PROJECTS</span><strong>项目空间</strong></header>
        <label htmlFor="m3-project-search">查找项目</label>
        <input id="m3-project-search" type="search" placeholder="名称或状态" />
        <AccessibleIndex label="项目列表" selectedId="m3-project-current" items={[
          { id: "m3-project-current", label: "algorithm_practice", description: "当前 · active", group: "01" },
          { id: "m3-project-cockpit", label: "cockpit-next", description: "迁移中", group: "02" },
          { id: "m3-project-idea", label: "idea-factory", description: "观察中", group: "03" },
        ]} />
      </div>}
      trace={<ContextTrace segments={[
        { id: "space", label: "Context", value: "空间", href: "/?v=map&kind=projects" },
        { id: "domain", label: "Domain", value: "项目" },
        { id: "object", label: "Object", value: "algorithm_practice", current: true },
        { id: "material", label: "Material", value: "概览" },
      ]} />}
      workspace={<F2ObjectWorkspace
        label="Project 概览"
        route={{ canonicalHref: "/milestones/m3?v=map&kind=projects&obj=project%3Aalgorithm_practice", restorationKey: "m3-preview-title" }}
        identity={<IdentityJudgementBand
          eyebrow="Project · active"
          title="algorithm_practice"
          meta={<span>算法训练 · Founder 可见 · 本周 5/8</span>}
          judgement={<><strong>建议下一步</strong><p>先验证“DP 的瓶颈是状态定义”，再决定是否增加题量。</p></>}
          actions={<button type="button">记录进展</button>}
        />}
        toolbar={<div className="oc-m3-material-nav" aria-label="Project 材料导航">
          <a href="#overview" aria-current="page">概览</a><a href="#intent">意图</a><a href="#memory">记忆</a><a href="#tasks">任务</a>
        </div>}
        primary={<article className="oc-m3-project-overview" id="m3-preview-title" tabIndex={-1}>
          <section><p>Current direction</p><h2>状态定义不是知识点，是当前训练瓶颈。</h2><span>本周已完成 5/8 道数组与字符串练习。继续堆题只会隐藏推导耗时，下一轮先记录状态选择、转移推导、实现和调试四段时间。</span></section>
          <div className="oc-m3-readings" aria-label="项目读数">
            <div><small>本周进度</small><strong>5 / 8</strong><span>按计划</span></div>
            <div><small>当前判断</small><strong>DP state</strong><span>等待验证</span></div>
            <div><small>最近证据</small><strong>18:42</strong><span>训练记录</span></div>
          </div>
          <section><p>Evidence thread</p><h3>为什么现在先测状态定义？</h3><ol><li>三次卡顿都发生在写转移式之前。</li><li>实现阶段耗时稳定，没有随题目难度明显增加。</li><li>记录四段耗时后，才能决定训练配比。</li></ol></section>
        </article>}
        detail={<aside className="oc-m3-detail"><p>Related task</p><h2>Task #305</h2><strong>DP 状态定义复盘</strong><dl><div><dt>状态</dt><dd>进行中</dd></div><div><dt>下一次</dt><dd>今晚 20:30</dd></div><div><dt>Session</dt><dd>尚未创建</dd></div></dl><button type="button">打开任务</button></aside>}
        evidence={<EvidenceFooter observedAt="2026-09-01T18:42:00+08:00" items={[{ label: "Truth", value: "Project declaration" }, { label: "Route", value: "project:algorithm_practice" }, { label: "Mode", value: "M3 preview · read-only" }]} />}
      />}
    />
  );
}

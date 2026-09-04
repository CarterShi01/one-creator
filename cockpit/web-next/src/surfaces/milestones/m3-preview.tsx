import { F0ContextShell, F2ObjectWorkspace } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { WorkspaceUiProvider } from "@/state";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import "./m3-preview.css";

export function M3FloorplanPreview() {
  return <WorkspaceUiProvider>
    <F0ContextShell
      label="Cockpit Next M3 Floorplan 预览"
      systemBar={<header className="oc-m3-system-bar"><a href="/milestones/m1" aria-label="返回里程碑首页">OC</a><strong>One Creator</strong><span>Cockpit Next · Floorplan preview</span></header>}
      navigation={<ApplicationNavigation active="space" currentSurfaceId="space.projects.index" collapsed={false} version="v2.3.0" buildRevision="preview" onNavigate={(href) => window.location.assign(href)} />}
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
        tertiaryNavigation={<div className="oc-m3-material-nav" aria-label="Project 材料导航">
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
  </WorkspaceUiProvider>;
}

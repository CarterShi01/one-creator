// Builds static mockups: 4 directions x 5 pages. Usage: node build.mjs
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "out");
mkdirSync(out, { recursive: true });

const STROKE = { a: 1.5, b: 1.6, c: 1.5, d: 1.75, e: 1.5 };
let theme = "";
let scheme = "a";
let showHover = false;
const cache = new Map();
function ic(name, size = 16) {
  if (!cache.has(name)) cache.set(name, readFileSync(join(here, "node_modules/lucide-static/icons", `${name}.svg`), "utf8"));
  const inner = cache.get(name).replace(/^[\s\S]*?<svg[^>]*>/, "").replace(/<\/svg>\s*$/, "");
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${STROKE[scheme]}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
}
// The real mark geometry, copied from tools/brand/mark.mjs.
const mark = (size = 20) => `<svg class="mark" width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M15 23a16 16.5 0 1 0 32 0a16 16.5 0 1 0-32 0zM22.3 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0zM34.7 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0z"/><path fill="none" stroke="currentColor" stroke-width="5.4" stroke-linecap="round" d="M19 31C15 38 9 40 5.5 35M43 30C47 35 54.5 33.5 56 25.5M24 35C23 43 18 48 11.5 48M38 35C39 43 44 48 50.5 48M29 36C29 44 27.5 50 22.5 54.5M33 36C33 44 34.5 50 39.5 54.5"/><circle class="mark-dot" cx="56.5" cy="19" r="4"/></svg>`;

const NAV = [
  { id: "agent", label: "Agent", icon: "bot" },
  { id: "project", label: "项目", icon: "folder" },
  { id: "team", label: "团队", icon: "users" },
  { id: "work", label: "工作", icon: "list-checks" },
  { id: "automation", label: "自动化", icon: "workflow", children: ["中控", "消息", "执行", "定时"], count: 1 },
  { id: "system", label: "系统", icon: "settings-2" },
];

// kind "agent": copies one sentence for the person's Agent. kind "direct": runs at once.
const RIBBON = {
  project: [
    { g: "New", items: [["记下对话", "message-square-plus", "agent"], ["新建子项目", "folder-plus", "agent"], ["新建一页", "file-plus", "direct"], ["上传", "upload", "direct"]] },
    { g: "Use", items: [["带上开工", "send", "agent"], ["拆成任务", "list-tree", "agent"]] },
    { g: "Organize", items: [["整理", "layers", "agent"], ["合并", "merge", "agent"], ["提炼", "funnel", "agent"], ["编辑", "pencil", "direct"], ["移动", "folder-input", "direct"], ["回收", "trash-2", "direct"], ["暂停", "pause", "direct"], ["继续", "play", "direct"], ["归档", "archive", "direct"]] },
    { g: "Review", items: [["待决定", "circle-check", "direct", 1], ["改动记录", "history", "direct"]] },
  ],
  agent: [
    { g: "New", items: [["接入 Agent", "plus", "direct"]] },
    { g: "Organize", items: [["整理会话", "layers", "agent"], ["归档会话", "archive", "agent"]] },
    { g: "Review", items: [["待决定", "circle-check", "direct", 1], ["改动记录", "history", "direct"]] },
  ],
  work: [
    { g: "New", items: [["拆成子任务", "list-tree", "agent"], ["补充说明", "message-square-text", "direct"]] },
    { g: "Use", items: [["领这个任务", "hand", "agent"], ["讲讲结果", "message-circle-question-mark", "agent"]] },
    { g: "Organize", items: [["改状态", "circle-dot", "direct"], ["暂停", "pause", "direct"], ["停止", "square", "direct"], ["归档", "archive", "direct"]] },
    { g: "Review", items: [["待决定", "circle-check", "direct"], ["改动记录", "history", "direct"]] },
  ],
};
const SENTENCE = { project: "请用 OC 的 project/organize 整理项目「algorithm_practice」的资料。" };

const PAGES = {
  project: { nav: "project", crumb: ["项目", "学习", "algorithm_practice"], title: "项目" },
  agent: { nav: "agent", crumb: ["Agent"], title: "Agent" },
  work: { nav: "work", crumb: ["工作", "DP 状态定义复盘"], title: "工作" },
  messages: { nav: "automation", sub: "消息", crumb: ["自动化", "消息"], title: "消息" },
  firstrun: { title: "连接第一个 Agent" },
};

function nav(page) {
  const p = PAGES[page];
  const rail = scheme === "c";
  const items = NAV.map((n) => {
    const active = n.id === p.nav;
    const open = active && n.children && !rail;
    const kids = open ? `<ul class="nav-sub">${n.children.map((c) => `<li class="${c === p.sub ? "on" : ""}">${c}${c === "消息" ? `<span class="nav-n">1</span>` : ""}</li>`).join("")}</ul>` : "";
    return `<li class="nav-i ${active ? "on" : ""}"><a>${ic(n.icon, rail ? 20 : 16)}<span class="nav-t">${n.label}</span>${n.count && !open ? `<span class="nav-n">${n.count}</span>` : ""}${n.children && !rail ? `<span class="nav-c">${ic(open ? "chevron-down" : "chevron-right", 14)}</span>` : ""}</a>${kids}</li>`;
  }).join("");
  return `<aside class="nav"><div class="brand">${mark(rail ? 24 : 20)}<span class="brand-t">ContextOctopus</span></div><ul class="nav-l">${items}</ul><div class="nav-foot"><div class="nav-space">${ic("hard-drive", 14)}<span><b>这台电脑</b><i>资料存在 ~/OC</i></span></div><a class="nav-help">${ic("circle-question-mark", rail ? 20 : 16)}<span class="nav-t">帮助</span></a></div></aside>`;
}

function top(page) {
  const p = PAGES[page];
  const crumb = p.crumb.map((c, i) => `<span class="${i === p.crumb.length - 1 ? "cur" : ""}">${c}</span>`).join(`<i class="sep">/</i>`);
  return `<header class="top"><button class="icon-btn top-toggle">${ic("panel-left", 16)}</button><div class="crumb">${crumb}</div><div class="top-sp"></div><div class="sync"><i class="dot"></i>已同步 · 14:20</div><div class="search">${ic("search", 14)}<span>搜索或前往…</span><kbd>Ctrl K</kbd></div><button class="icon-btn bell">${ic("bell", 16)}<i class="badge">1</i></button><div class="acct"><span class="avatar">P</span><span class="acct-n">Private Builder</span>${ic("chevron-down", 14)}</div></header>`;
}

const subtabs = (page) => PAGES[page].sub ? `<nav class="subtabs">${NAV.find((n) => n.id === PAGES[page].nav).children.map((c) => `<a class="${c === PAGES[page].sub ? "on" : ""}">${c}${c === "消息" ? `<em>2</em>` : ""}</a>`).join("")}</nav>` : "";

const cmd = ([label, icon, kind, count], size) => `<button class="rc k-${kind}" title="${label}"><span class="rc-i">${ic(icon, size)}${count ? `<i class="badge">${count}</i>` : ""}</span><span class="rc-t">${label}</span>${kind === "agent" ? `<span class="rc-k">${ic("copy", 10)}</span>` : ""}</button>`;

const hoverCard = (page) => showHover && SENTENCE[page] ? `<div class="hover"><b>整理</b><p>把散乱的资料归到合适的位置，重复的合在一起。</p><q>${SENTENCE[page]}</q><small>${ic("copy", 12)}点击复制，粘贴到你的任意 Agent 里发送</small></div>` : "";

function ribbon(page) {
  const groups = RIBBON[page];
  if (!groups) return "";
  if (scheme === "a" || scheme === "e") {
    // One slim command bar. Agent actions stay visible; routine direct operations of a long group fold into 更多.
    const body = groups.map((g) => {
      let items = g.items, more = "";
      if (items.length > 6) { items = items.slice(0, 4); more = `<button class="rc k-direct more">${ic("ellipsis", 16)}<span class="rc-t">更多</span></button>`; }
      return `<div class="rg"><span class="rg-l">${g.g}</span>${items.map((i) => cmd(i, 15)).join("")}${more}</div>`;
    }).join("");
    const line = scheme === "e" && showHover && SENTENCE[page] ? `<div class="strip"><span class="strip-l">整理 · 点击会复制这句话</span><code>${SENTENCE[page]}</code><span class="strip-k">${ic("copy", 12)}粘贴到你的任意 Agent 里发送</span></div>` : "";
    return `<div class="ribbon ${line ? "has-strip" : ""}"><div class="rbar">${body}</div>${line}</div>`;
  }
  if (scheme === "b") {
    const body = groups.map((g) => `<div class="rg"><div class="rg-c">${g.items.map((i) => cmd(i, 19)).join("")}</div><span class="rg-l">${g.g}</span></div>`).join("");
    return `<div class="ribbon">${body}${showHover ? `<div class="toast">${ic("check", 14)}已复制，去你的 Agent 里粘贴发送</div>` : ""}</div>`;
  }
  if (scheme === "c") {
    // Office idiom: Agent actions are large buttons, direct operations are small stacked ones.
    const body = groups.map((g) => {
      const big = g.items.filter((i) => i[2] === "agent" || g.items.length <= 2);
      const small = g.items.filter((i) => !big.includes(i));
      const cols = [];
      for (let i = 0; i < small.length; i += 3) cols.push(`<div class="rs">${small.slice(i, i + 3).map((x) => cmd(x, 15)).join("")}</div>`);
      return `<div class="rg"><div class="rg-c"><div class="rb">${big.map((i) => cmd(i, 22)).join("")}</div>${cols.join("")}</div><span class="rg-l">${g.g}</span></div>`;
    }).join("");
    return `<div class="ribbon">${body}<div class="ribbon-legend"><span><i class="lg k-agent"></i>复制一句话给 Agent</span><span><i class="lg"></i>直接执行</span></div>${hoverCard(page)}</div>`;
  }
  // d: tabbed ribbon. One group shows at a time; the sentence that will be copied is shown in place.
  const activeIndex = page === "project" ? 2 : page === "work" ? 1 : groups.length - 1;
  const tabs = groups.map((g, i) => `<button class="rt ${i === activeIndex ? "on" : ""}">${g.g}<i>${g.items.length}</i></button>`).join("");
  const g = groups[activeIndex];
  const agentItems = g.items.filter((i) => i[2] === "agent"), direct = g.items.filter((i) => i[2] !== "agent");
  const strip = SENTENCE[page] ? `<div class="strip"><span class="strip-l">整理 · 将复制</span><code>${SENTENCE[page]}</code><button class="btn sm">${ic("copy", 13)}复制</button></div>` : "";
  return `<div class="ribbon"><div class="rtabs">${tabs}</div><div class="rrow">${agentItems.map((i) => cmd(i, 15)).join("")}${agentItems.length && direct.length ? `<i class="rdiv"></i>` : ""}${direct.map((i) => cmd(i, 15)).join("")}</div>${strip}</div>`;
}

const st = (text, tone) => `<span class="st ${tone}"><i></i>${text}</span>`;

function rail(decision, activity) {
  const d = decision ? `<div class="decision"><div class="d-kind">${decision.kind}</div><p>${decision.text}</p><div class="d-meta">${decision.meta}</div><div class="d-actions"><button class="btn primary">同意</button><button class="btn">拒绝</button><button class="btn ghost">${decision.look}</button></div></div>` : `<p class="empty-line">现在没有等你决定的改动。</p>`;
  const a = activity.map(([who, what, when]) => `<li><i class="tl"></i><div><span class="who">${who}</span>${what}</div><time>${when}</time></li>`).join("");
  return `<aside class="rail"><section class="rail-sec"><h3>等你决定<span class="count ${decision ? "" : "zero"}">${decision ? 1 : 0}</span></h3>${d}</section><section class="rail-sec"><h3>改动记录</h3><ol class="activity">${a}</ol><a class="rail-more">查看全部改动</a></section></aside>`;
}

const ACT = [["Claude Code", "更新了「训练判断」", "今天 14:20"], ["你", "新建了「运行手册 / 周复盘」", "今天 11:02"], ["Codex", "把 3 页笔记合并为「状态定义」", "昨天 21:47"], ["Claude Code", "记下了一段对话", "11月21日"]];

function projectBody() {
  const tree = [
    ["全部项目", "house", 0, ""], ["学习", "folder-open", 0, "3"], ["algorithm_practice", "target", 1, "", true], ["英语口语", "target", 1, ""], ["读书笔记", "target", 1, ""],
    ["工作", "folder", 0, "2"], ["家庭", "folder", 0, "1"],
  ].map(([t, i, lvl, n, on]) => `<li class="t-i lv${lvl} ${on ? "on" : ""}">${ic(i, 15)}<span>${t}</span>${n ? `<em>${n}</em>` : ""}</li>`).join("");
  const secs = [["资料", 1, true], ["笔记", 4], ["产品", 0], ["设计", 2], ["决策", 3], ["调研", 1], ["运行手册", 2], ["参考", 5]].map(([t, n, open]) => `<li class="toc-i ${open ? "open" : ""}">${ic(open ? "chevron-down" : "chevron-right", 14)}<span>${t}</span><em>${n}</em></li>${open ? `<li class="toc-p on">${ic("file-text", 14)}<span>训练判断</span></li>` : ""}`).join("");
  return `<div class="cols">
  <section class="tree"><div class="field">${ic("search", 14)}<span>搜索项目</span></div><ul class="treelist">${tree}</ul></section>
  <section class="detail">
    <header class="obj-head"><div class="obj-t"><h1>algorithm_practice</h1>${st("进行中", "ok")}</div>
      <p class="purpose">建立可复盘的算法训练闭环。</p>
      <dl class="facts"><div><dt>上级</dt><dd><a>学习</a></dd></div><div><dt>任务</dt><dd><a>卡住 1</a><span class="mid">·</span>进行中 1<span class="mid">·</span>完成 1</dd></div><div><dt>标签</dt><dd><span class="tag">knowledge</span></dd></div><div><dt>最近改动</dt><dd>今天 14:20 · Claude Code</dd></div></dl></header>
    <div class="content">
      <nav class="toc"><div class="toc-h"><span>内容</span><em>18 页</em></div><ul>${secs}</ul></nav>
      <article class="reader"><div class="r-crumb">资料 / 训练判断</div><h2>训练判断</h2><div class="r-meta">${ic("bot", 13)}Claude Code 写于今天 14:20<span class="mid">·</span>第 3 版<span class="mid">·</span><a>看历史</a></div>
        <p>三次卡顿都发生在状态定义阶段，而不是转移方程。先把「状态表示什么」写成一句话，再动手推方程。</p>
        <h3>下一步</h3><ul class="r-list"><li>每道题先写一句状态定义，再计时。</li><li>把三道题的耗时记录并到同一页，方便对比。</li></ul></article>
    </div>
  </section>
  ${rail({ kind: "整理方案", text: "想把「笔记」里重复的 3 页合并成「状态定义」，原页进回收站。", meta: "Claude Code · 20 分钟前", look: "看改动" }, ACT)}
</div>`;
}

function agentBody() {
  const agents = [
    { n: "Claude Code", s: "Singapore 2", k: "claude", tone: "ok", state: "托管中", facts: [["所在电脑", "这台电脑"], ["最近调用", "20 分钟前"], ["领任务", "它自己来领"], ["会话", "2 段 · 1 段待你批准"]] },
    { n: "Codex", s: "studio-mac", k: "codex", tone: "idle", state: "由你提醒", facts: [["所在电脑", "studio-mac"], ["最近调用", "还没有调用过"], ["领任务", "有活时你提醒它"], ["会话", "还没归档过"]] },
  ].map((a) => `<article class="agent"><header><span class="a-av">${ic("bot", 18)}</span><div class="a-n"><b>${a.n}</b><i>${a.k} · ${a.s}</i></div>${st(a.state, a.tone)}</header><dl>${a.facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl><footer><a>查看会话</a><a>连接详情</a></footer></article>`).join("");
  return `<div class="cols two">
  <section class="detail pad">
    <header class="page-h"><h1>Agent</h1><p>2 个 Agent 连着你的 OC</p></header>
    <div class="tabs"><a class="on">已连接<em>2</em></a><a>接入新 Agent</a></div>
    <div class="agents">${agents}</div>
    <div class="hint">${ic("shield-check", 15)}<span>Agent 只能通过你在浏览器里同意过的连接读写这里的资料，随时可以在「连接详情」里收回。</span></div>
  </section>
  ${rail({ kind: "归档方案", text: "想把「DP 复盘会话」归入项目「algorithm_practice」，共 1 页。", meta: "Claude Code · 20 分钟前", look: "看方案" }, ACT.slice(0, 3))}
</div>`;
}

function workBody() {
  const groups = [["卡住", [["DP 状态定义复盘", "#305", true]]], ["进行中", [["比较状态定义瓶颈", "#304"]]], ["完成", [["整理三道题的耗时记录", "#303"], ["收集近两周错题", "#301"]]]]
    .map(([g, items]) => `<li class="wl-g">${g}<em>${items.length}</em></li>${items.map(([t, id, on]) => `<li class="wl-i ${on ? "on" : ""}"><span>${t}</span><code>${id}</code></li>`).join("")}`).join("");
  const rows = [["事项说明", "整件事的目标、范围、约束与成功标准", "已有内容", "ok"], ["任务约定", "目标、范围与完成标准", "已有内容", "ok"], ["上游交接", "上游任务自动汇入的发现", "已有内容", "ok"], ["续做笔记", "留给下一次继续工作的现场说明", "等待产生", "idle"], ["执行发现", "提供给你和下游任务的可靠结论", "等待产生", "idle"]]
    .map(([t, d, s, tone]) => `<li>${ic("file-text", 15)}<div><b>${t}</b><i>${d}</i></div>${st(s, tone)}</li>`).join("");
  return `<div class="cols">
  <section class="tree"><div class="seg"><a>看板</a><a class="on">依赖图</a></div><ul class="worklist">${groups}</ul></section>
  <section class="detail">
    <header class="obj-head"><div class="obj-t"><h1>DP 状态定义复盘</h1>${st("等你回答", "warn")}<code class="id">#305</code></div>
      <p class="purpose">对最近三道题记录四段耗时，找出卡在哪一步。</p>
      <dl class="facts"><div><dt>项目</dt><dd><a>algorithm_practice</a></dd></div><div><dt>谁在做</dt><dd>Claude Code · Singapore 2</dd></div><div><dt>推进方式</dt><dd>我来推进</dd></div><div><dt>要先完成</dt><dd><a>#304</a></dd></div></dl></header>
    <div class="ask">${ic("message-circle-question-mark", 16)}<div><b>Claude Code 在等你回答</b><p>第三题的耗时没有记录，是跳过它，还是按估算的 25 分钟算？</p></div><button class="btn primary">回答</button></div>
    <div class="content one"><div class="sec-h"><span>内容</span><em>协作材料，随执行自动流转</em></div><ul class="rows">${rows}</ul></div>
  </section>
  ${rail(null, [["Claude Code", "提出了一个问题", "今天 14:05"], ["Claude Code", "领了这个任务", "今天 13:40"], ["你", "新建了任务 #305", "今天 13:32"]])}
</div>`;
}

function messagesBody() {
  const rows = [
    ["系统告警", "决定是否调整动态规划训练配比", "核对三道题的状态定义耗时，再记录判断。", "中控 · Muse", "14:05", "等你", "warn", true],
    ["任务提问", "DP 状态定义复盘：第三题耗时怎么算", "跳过它，还是按估算的 25 分钟算？", "Claude Code", "13:58", "等你", "warn"],
    ["改动通知", "「笔记」里 3 页被合并为「状态定义」", "原页已进回收站，30 天内可以恢复。", "Codex", "昨天", "已处理", "idle"],
    ["定时汇报", "本周训练小结", "完成 4 题，平均耗时比上周少 6 分钟。", "中控 · Muse", "周一", "已处理", "idle"],
  ].map(([k, t, d, from, when, s, tone, unread]) => `<li class="msg ${unread ? "unread" : ""}"><i class="m-dot"></i><div class="m-main"><div class="m-k">${k}</div><b>${t}</b><p>${d}</p></div><span class="m-from">${from}</span><time>${when}</time>${st(s, tone)}</li>`).join("");
  return `<div class="cols two">
  <section class="detail pad">
    <header class="page-h"><h1>消息</h1><p>2 条等你 · 0 条等中控 · 0 条执行中</p><div class="page-a"><button class="btn">${ic("copy", 13)}交给 Agent 审阅</button></div></header>
    <div class="filters"><div class="seg"><a class="on">等你<em>2</em></a><a>等中控<em>0</em></a><a>执行中<em>0</em></a><a>全部</a></div><div class="field sm">${ic("list-filter", 14)}<span>全部类型</span>${ic("chevron-down", 13)}</div></div>
    <ul class="msgs">${rows}</ul>
    <div class="list-foot"><span>显示 4 条</span><span>自动更新 · 上次 14:20</span></div>
  </section>
  <aside class="rail"><section class="rail-sec"><h3>决定是否调整动态规划训练配比</h3><div class="m-detail"><div class="d-meta">系统告警 · 重要 · 中控 Muse · 今天 14:05</div><p>最近三道动态规划题都卡在状态定义。建议把本周配比从「3 道新题」改为「1 道新题 + 2 道复盘」。</p><div class="d-actions"><button class="btn primary">调整</button><button class="btn">保持不变</button><button class="btn ghost">看依据</button></div></div></section><section class="rail-sec"><h3>来源</h3><ol class="activity"><li><i class="tl"></i><div><span class="who">Claude Code</span>提交了三道题的耗时记录</div><time>13:40</time></li><li><i class="tl"></i><div><span class="who">中控 Muse</span>判断需要你来决定</div><time>14:05</time></li></ol></section></aside>
</div>`;
}

function firstrunPage() {
  return `<div class="fr"><header class="fr-top"><div class="brand">${mark(22)}<span class="brand-t">ContextOctopus</span></div><div class="fr-state">${st("在这台电脑上运行", "ok")}<span>ada@example.com</span></div></header>
  <main class="fr-main"><ol class="steps"><li class="done">${ic("check", 13)}<span>启动</span></li><li class="done">${ic("check", 13)}<span>在浏览器确认</span></li><li class="cur"><i>3</i><span>连接 Agent</span></li></ol>
    <h1>连接你的第一个 Agent</h1><p class="lead">连上以后，Agent 做过的工作和留下的资料会出现在这里，由你长期保存。</p>
    <section class="fr-card"><div class="fr-l">1 · 选择你的 Agent</div><div class="seg wide"><a class="on">Claude Code</a><a>Codex</a><a>其他 Agent</a></div>
      <div class="fr-l">2 · 在终端里运行</div><div class="codebox"><code>claude mcp add --transport http oc http://127.0.0.1:8787/mcp</code><button class="btn primary">${ic("copy", 14)}复制命令</button></div>
      <div class="fr-l">3 · 在 Claude Code 里输入 <code class="inl">/mcp</code>，选择 oc，在浏览器里同意一次</div>
      <div class="waiting"><i class="spin"></i><span>正在等待 Agent 连接…</span><a>稍后再连</a></div></section>
    <ul class="assure"><li>${ic("hard-drive", 15)}<div><b>资料只在这台电脑上</b><span>存在你自己的文件夹里，随时可以打开、备份。</span></div></li><li>${ic("shield-check", 15)}<div><b>只有你同意过的 Agent 能连</b><span>每个连接都能单独收回。</span></div></li><li>${ic("monitor-smartphone", 15)}<div><b>想在别的设备上用</b><span>把 OC 装到你自己的服务器。<a>查看方法</a></span></div></li></ul>
  </main></div>`;
}

const THEMES = [["paper", "暖白", "默认"], ["cool", "冷灰", ""], ["ink", "暖黑", ""], ["abyss", "深海", ""]];
function appearanceBody() {
  const card = ([id, name, note], on) => `<label class="th ${on ? "on" : ""}"><div class="th-p t-${id}"><i class="p-nav"></i><i class="p-main"><b></b><u></u><u></u><u class="s"></u><em></em></i><i class="p-rail"></i></div><div class="th-n"><span class="radio"></span>${name}${note ? `<small>${note}</small>` : ""}</div></label>`;
  return `<div class="cols two"><section class="detail pad"><header class="page-h"><h1>外观</h1><p>只影响这台设备上的显示</p></header>
    <div class="set"><div class="set-l"><b>色调</b><span>也可以按 Ctrl K 输入「色调」直接切换。</span></div><div class="ths">${THEMES.map((t) => card(t, t[0] === (theme || "paper"))).join("")}</div></div>
    <div class="set"><div class="set-l"><b>跟随系统明暗</b><span>系统切到深色时自动换成下面选的深色色调。</span></div><div class="set-c"><span class="switch on"></span><div class="field sm"><span>白天 暖白</span>${ic("chevron-down", 13)}</div><div class="field sm"><span>夜间 暖黑</span>${ic("chevron-down", 13)}</div></div></div>
    <div class="set"><div class="set-l"><b>密度</b><span>紧凑模式一屏能看到更多行。</span></div><div class="set-c"><div class="seg"><a class="on">舒适</a><a>紧凑</a></div></div></div>
  </section><aside class="rail"></aside></div>`;
}
PAGES.appearance = { nav: "system", crumb: ["系统", "设置", "外观"], title: "外观" };
const BODY = { project: projectBody, agent: agentBody, work: workBody, messages: messagesBody, appearance: appearanceBody };

function emit(dir, css, bodyClass, files) {
  mkdirSync(join(out, dir), { recursive: true });
  for (const file of files) {
    const page = file.replace("-hover", "");
    showHover = file.endsWith("-hover");
    const inner = page === "firstrun" ? firstrunPage() : `<div class="app">${nav(page)}<div class="main">${top(page)}${subtabs(page)}${ribbon(page)}<div class="body">${BODY[page]()}</div></div></div>`;
    writeFileSync(join(out, dir, `${file}.html`), `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>${dir}-${file}</title><link rel="stylesheet" href="../../css/fonts.css"><link rel="stylesheet" href="../../css/base.css">${css.map((c) => `<link rel="stylesheet" href="../../css/${c}.css">`).join("")}</head><body class="${bodyClass} p-${page}">${inner}</body></html>`);
  }
}
const FIVE = ["project", "agent", "work", "messages", "firstrun"];
for (const s of ["a", "b", "c", "d"]) { scheme = s; theme = ""; emit(s, [s], `s-${s}`, [...FIVE, "project-hover"]); }
scheme = "e";
for (const [id] of THEMES) { theme = id; emit(`e-${id}`, ["a", "e"], `s-e t-${id}`, id === "paper" ? [...FIVE, "project-hover", "appearance"] : ["project", "agent", "messages", "firstrun"]); }
console.log("built");

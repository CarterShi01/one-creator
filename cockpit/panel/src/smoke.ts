import { readFileSync } from "node:fs";
import { buildRecords, buildRuns, project } from "./project.js";
import {
  acceptBoardAction,
  boardActionToolCall,
  boardCardVisible,
  buildBoardCardDetail,
  buildBoardGraphs,
  buildBoards,
  buildCronJobs,
  sanitizeBoards,
  sanitizeCronJobs,
  sanitizeBoardGraphs,
} from "./board.js";
import { BOARD_ACTIONS, BOARD_CARD_STATUS, BOARD_COLUMNS } from "../../contract/board.js";
import { selftest as consultSelftest } from "./consult.js";
import { intentToolCall } from "./intent-tool.js";
import { signInteraction, verifyInteractionSignature } from "./interaction-signature.js";
import { acceptWorkItemCreate, buildWorkItems, workItemResult, workItemToolCall } from "./work-items.js";
import { acceptProjectCreate } from "./project-create.js";
import {
  acceptRecordSource,
  intentRecord,
  persistRecord,
  signRecordRetry,
  verifyRecordRetry,
} from "./records.js";
import { accept as acceptIntent } from "./intents.js";
import {
  authenticatePrincipal,
  brainPrincipalFromSession,
  issueBrainSession,
  issuePrincipalSession,
  kindToRole,
  ownedBy,
  parsePartnerLogins,
  principalFromSession,
  roleToKind,
  scopeCockpit,
  workItemOwner,
} from "./principal.js";
import { SHARED_FIELDS, SNAPSHOT_SCOPE } from "../../contract/scoping.js";
import { _headersFor } from "./tunnel.js";
import {
  SESSION_COOKIE,
  clearedCookie,
  cookieFrom,
  createLoginThrottle,
  credentialsOk,
  issueSession,
  sessionClaims,
  loginEnabled,
  sessionCookie,
  sessionUser,
  type LoginConfig,
} from "./session.js";
import { config, envNum, envStr } from "./config.js";
import type { BrainSnapshot } from "../../contract/snapshot.js";
import type { CockpitSnapshot, Severity } from "../../contract/cockpit.js";
import { loadSemanticCatalog } from "./semantic/catalog.js";
import { searchSemanticCatalog } from "./semantic/search.js";
import { toSemanticBundle } from "./semantic/to-prompt.js";
import { L0_CAPABILITIES, capabilitiesForAudience } from "./capabilities.js";
import { ACTION_FLOWS, actionFlowById, actionFlowsFor } from "./actions/registry.js";
import { approvalArgs, withApproval } from "./approval.js";
import { acceptAgentStart } from "./agent.js";
import { boundedText, deskMutationRequest, deskPath, deskReadRequest,
  memoryReadRequest, projectIntentReadRequest } from "./authority.js";

/**
 * 投影层 + bot 层冒烟测试 —— 不需要 bus、不需要私域、**不需要真 LLM key**,
 * 喂一份真实快照 JSON 即可跑。
 *
 * 用法:npm run smoke -- <snapshot.json>
 *   快照样本在私域侧:one-creator 的 `dumper/fixtures/populated.json`。
 *   本仓不存它 —— 快照是私域产物,拷一份进公网仓就多一份会漂移的副本。
 *
 * ⚠ 不要改回 `node --experimental-strip-types src/smoke.ts`:那个标志要 Node 22+,
 *   而部署机可能是 Node 20 —— 实测过会直接 `node: bad option`(2026-07-26 核心机回报)。
 *   跑编译产物就没这个耦合。
 *
 * 盯住的是**契约不变式**,不是像素:
 * · read-model 必填字段齐全(前端 tsc 才不会在 M6 接上后炸)
 * · messages 按 severity desc 预排(§3 说后端预排)
 * · 投影不放大权限:快照里没有的正文,投影后也不能有
 * · bot 送给 LLM 的上下文同样不放大权限,且不让模型发明 URL
 * · ask 的配额闸真的挡得住(**用假时钟测,不靠等**)
 * · 登录会话的签名/过期/篡改/节流 —— "锁装了等于没装"最容易发生在这几个分支上
 *
 * bot 那段用**本地 stub LLM**跑通全链路。这比拿真 key 跑一次更可靠:
 * key 会过期、会被吊销、会让 CI 依赖外部服务,而契约不会 —— 要验的是我们的请求形状与
 * 错误分支,不是供应商今天在不在线。
 */

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

let passed = 0;
const failures: string[] = [];

function check(name: string, cond: boolean): void {
  if (cond) passed += 1;
  else failures.push(name);
}

const file = process.argv[2];
if (!file) {
  console.error("用法:npm run smoke -- <snapshot.json>");
  console.error("  快照样本:one-creator 的 dumper/fixtures/populated.json");
  process.exit(2);
}

const raw = JSON.parse(readFileSync(file, "utf8")) as BrainSnapshot;
const snap: CockpitSnapshot = project(raw, []);

const targetedAgentStart = acceptAgentStart({
  message: "inspect",
  session_id: "session-1",
  action_target_ref: "project://one-creator",
}, 2000);
check("Agent ingress accepts one controlled Action target ref",
  targetedAgentStart.ok && targetedAgentStart.value.action_target_ref === "project://one-creator");
check("Agent ingress keeps target authority fields server-owned",
  !acceptAgentStart({ message: "inspect", action_target_ref: "project://one-creator", budget: 99 }, 2000).ok
  && !acceptAgentStart({ message: "inspect", metadata: {} }, 2000).ok);
check("Agent ingress remains compatible without an Action target",
  acceptAgentStart({ message: "plain chat" }, 2000).ok);

// A digest-bound approval must survive the Panel's final call construction.
// This guards the generated mutation set as well as the small transport helper:
// a regression in either used to leave the UI with a harmless-looking legacy
// receipt that the fail-closed writer correctly refused.
{
  const bound = withApproval({
    tool: "workitem_create",
    args: { request_id: "approval-smoke", project_ref: "project://demo" },
  }, {
    ...approvalArgs("records://approval-smoke", "cockpit:workitem"),
    approval_binding: "approval-binding:0123456789abcdef0123456789abcdef",
  });
  const boundArgs = bound.args as Record<string, unknown>;
  check("显式 mutation 在 Panel 终端调用中携带一次性 approval_binding",
    boundArgs.approval_binding === "approval-binding:0123456789abcdef0123456789abcdef"
    && boundArgs.approval_ref === "records://approval-smoke");
  const read = withApproval({ tool: "project_intent_get", args: { node_ref: "project-intent://demo/I-0A1B2C3D4E5F" } }, {
    ...approvalArgs("records://unused", "cockpit:workitem"), approval_binding: "approval-binding:unused",
  });
  check("非显式工具不会因确认参数而改变调用形状", !("approval_binding" in (read.args as Record<string, unknown>)));
}

// 本地 Semantic Catalog:运行时零网络;Partner 目录必须在构建时就没有 private 卡。
const founderSemantic = loadSemanticCatalog("founder");
const partnerSemantic = loadSemanticCatalog("partner");
check("语义目录:Founder 包含核心概念", founderSemantic.byId.has("concept.system.one-creator"));
check("语义目录:Partner 构造式排除 private 卡",
  partnerSemantic.cards.every((card) => card.exposure !== "private" && card.audiences.includes("partner")));
const goalSearch = searchSemanticCatalog(founderSemantic, "Area 和 Goal 有什么区别?", { view: "goals" });
check("语义检索:中英文问题召回 Area+Goal",
  goalSearch.cards.some((card) => card.id === "concept.goal.area")
  && goalSearch.cards.some((card) => card.id === "concept.goal.goal"));
const goalBundle = toSemanticBundle(goalSearch);
check("语义 prompt:最多六卡且不超过 6000 字节",
  goalBundle.refs.length <= 6 && Buffer.byteLength(goalBundle.prompt, "utf8") <= 6000);

// ── First-class Authority request boundaries ──────────────────────────────
{
  const founder = { kind: "founder", id: "founder" };
  const partner = { kind: "partner", id: "alice", projects: ["public"] };
  check("Memory read accepts scoped stable refs with a bounded body",
    !('error' in memoryReadRequest(new URL(
      "http://x/api/memory/read?ref=memory://project/public&byte_budget=4096"), partner)));
  const deniedGlobal = memoryReadRequest(new URL(
    "http://x/api/memory/read?ref=memory://global/MEMORY.md"), partner);
  check("Memory global is founder-only and denial is not_found",
    'error' in deniedGlobal && deniedGlobal.error === "not_found"
    && !('error' in memoryReadRequest(new URL(
      "http://x/api/memory/read?ref=memory://global/MEMORY.md"), founder)));
  check("Memory rejects traversal and oversized budgets",
    'error' in memoryReadRequest(new URL(
      "http://x/api/memory/read?ref=memory://project/../private"), founder)
    && 'error' in memoryReadRequest(new URL(
      "http://x/api/memory/read?ref=memory://project/public&byte_budget=999999"), founder));
  check("Desk rejects traversal, absolute paths, backslashes, and NUL",
    ["../x", "/etc/passwd", "C:/secret", "a\\b", "a\0b"].every((value) => deskPath(value) === null));
  const forgedPrincipal = deskMutationRequest("mkdir", { path: "inbox", principal: "founder" });
  const forgedOwner = deskMutationRequest("write", { path: "x", content: "x", owner: "alice" });
  check("Desk owner/principal are never caller-controlled",
    'error' in forgedPrincipal && forgedPrincipal.error === "owner_is_authenticated"
    && 'error' in forgedOwner && forgedOwner.error === "owner_is_authenticated");
  const oversizedDesk = deskMutationRequest(
    "write", { path: "x", content: "x".repeat(8 * 1024 * 1024 + 1) });
  check("Desk write rejects unknown fields and oversize content",
    'error' in deskMutationRequest("write", { path: "x", content: "x", surprise: true })
    && 'error' in oversizedDesk && oversizedDesk.error === "body_too_large");
  check("Desk list/read budgets are closed and text truncation is disclosed",
    'error' in deskReadRequest(new URL("http://x/api/desk/list?limit=1001"), "list")
    && boundedText("你好世界", 6).truncated);

  // Project Intent node bodies (ADR 0109). The index is scoped in the snapshot
  // adapter; this endpoint hands out prose by ref, so it carries its own check.
  const okRef = "project-intent://public/I-0A1B2C3D4E5F";
  check("Project Intent read accepts a well-formed scoped ref",
    !('error' in projectIntentReadRequest(
      new URL(`http://x/api/project-intent/read?ref=${okRef}`), partner)));
  const foreign = projectIntentReadRequest(
    new URL("http://x/api/project-intent/read?ref=project-intent://secret/I-0A1B2C3D4E5F"), partner);
  check("Project Intent denies unauthorized projects as not_found",
    'error' in foreign && foreign.error === "not_found"
    && !('error' in projectIntentReadRequest(
      new URL("http://x/api/project-intent/read?ref=project-intent://secret/I-0A1B2C3D4E5F"), founder)));
  check("Project Intent rejects traversal, malformed node ids, and oversized budgets",
    [
      "project-intent://../secret/I-0A1B2C3D4E5F",
      "project-intent://public/../../etc/passwd",
      "project-intent://public/I-notxhex1234",
      "project-intent://public/X-0A1B2C3D4E5F",
      "project-intent://public/I-0A1B2C3D4E5",
      "memory://project/public",
    ].every((ref) => 'error' in projectIntentReadRequest(
      new URL(`http://x/api/project-intent/read?ref=${encodeURIComponent(ref)}`), founder))
    && 'error' in projectIntentReadRequest(
      new URL(`http://x/api/project-intent/read?ref=${okRef}&byte_budget=999999`), founder));
}
// ── 座舱这一面的待人项与跨活板计数(2026-08-06)──────────────────────────────
//
// 这两条钉的是**评审时确认的两个存量缺陷**,它们都属于同一个结构性失衡:
// 「人 → 系统」那半边做了,「系统 → 人」那半边一个字没动。
{
  const wiBoard = "demo/wi_abc-work";
  const brain = {
    schema_version: 1, generated_at: new Date().toISOString(), generator: "smoke",
    applied_intents: [], sources: {},
    focus: { }, decision_queue: [], work_pipeline: { ready: [], running: [], blocked: [], recent_events: [] },
    cost: {}, health: { components: [], summary: {} }, infra: { buckets: {} },
    learning: { memory: [], notebook: [] }, team: { roster: [] }, opportunity: [],
    projects: [{ slug: "demo", title: "Demo", category: "venture", substrate: "t0",
                 exposure: "public", board: "demo" }],
    // 项目板空、活板上有活 —— 这正是 ADR 0087 之后的真实形状。
    boards: { demo: { running: [], blocked: [], ready: [] },
              [wiBoard]: { running: [1, 2], blocked: [3], ready: [4] } },
    workitems: [{ id: "wi_abc", project_ref: "project://demo", title: "一件活",
                  business_status: "active", board_ref: `kanban://${wiBoard}`,
                  labels: {}, execution_state: "blocked", exceptions: [] }],
    pending: [{
      request_id: "ap_1", kind: "permission", source: "acp", question: "装依赖?",
      options: [{ optionId: "allow_once", name: "批准这一次", kind: "allow_once" },
                { optionId: "reject_once", name: "这次拒绝", kind: "reject_once" }],
      tool_call: { title: "npm i left-pad", kind: "execute" },
      card: "t_9", card_title: "实现登录", board: wiBoard, run_id: 7,
      asked_at: "2026-08-06T00:00:00Z", assignee: "dev",
    }],
  } as unknown as BrainSnapshot;
  const out = project(brain);

  const hitl = out.messages.find((m) => m.id.startsWith("hitl-"));
  check("座舱:待人项进收件箱并且是 critical(有人被挡住等你)",
    hitl != null && hitl.severity === "critical");
  check("座舱:待人项渲染成**真动作**(带 payload,不是说明文字)",
    (hitl?.actions ?? []).length === 2
    && (hitl?.actions ?? []).every((a) => a.payload != null));
  check("座舱:动作打的是 board.respond(与 /next 同一个 brain 工具),不是 agent_run_*",
    (hitl?.actions ?? []).every((a) =>
      (a.payload as Record<string, unknown>)?.action === "board.respond"
      && (a.payload as Record<string, unknown>)?.board === wiBoard));
  check("座舱:语义在 optionId,不在 kind(ACP 加新 kind 时不会静默错判)",
    (hitl?.actions ?? []).map((a) => (a.payload as Record<string, unknown>)?.option_id).join(",")
      === "allow_once,reject_once");
  check("座舱:问题与「它想干什么」都要给人看",
    (hitl?.guide ?? "").includes("装依赖") && (hitl?.summary ?? "").includes("npm i left-pad"));

  const card = out.projects[0].projects[0];
  check("座舱:项目卡计数**跨活板**聚合(ADR 0087 之后项目板本来就是空的)",
    card.running === 2 && card.blocked === 1 && card.ready === 1);
  check("座舱:项目徽标按活板上的证据也能亮(不再只匹配项目板)",
    card.attention != null);
}

// 自由评论动作退役后闭集为 17；`board.respond` 映到 `work_respond`。
check("L0 能力表:17 个稳定 ID 且没有重复定义", L0_CAPABILITIES.length === 17
  && new Set(L0_CAPABILITIES.map((cap) => cap.id)).size === L0_CAPABILITIES.length);
check("L0 能力表:Partner 构造式排除声明、派发、看板写、私域咨询与基建管理",
  capabilitiesForAudience("partner").every((cap) => cap.audiences.includes("partner"))
  && capabilitiesForAudience("partner").every((cap) => !["declaration.upsert", "workitem.create", "profile.ask", "infra.manage"].includes(cap.id))
  && capabilitiesForAudience("partner").every((cap) => !cap.id.startsWith("board.")));
// 笔记面的不对称是**故意的**(action-plane §7.2):写全开、读限 scope。
// 「写出去可以回收,读出去回不来」—— 与 intent 契约里 exposure 单向门同理。
// notebook 里有 growth/ 个人感悟与跨项目结论,partner 一旦能 grep 就收不回来了。
check("L0 能力表:Partner 可写笔记收件箱但读不到 vault",
  capabilitiesForAudience("partner").some((cap) => cap.id === "notebook.capture")
  && capabilitiesForAudience("partner").every((cap) => cap.id !== "recall.notebook")
  && capabilitiesForAudience("founder").some((cap) => cap.id === "recall.notebook"));
// ★ 从契约闭集**派生**,不写死清单(2026-08-03)。此前这里硬编码了四个 id,
//   于是 brain 侧放行 unblock/reassign/priority 之后,契约、注册表、这条断言三处
//   各自停在旧值而全绿 —— 断言写死了它要守的那个东西,就守不住任何变化。
//   ⚠️ executor 那一半随 ADR 0088 删掉了(L0 不再是 LLM 工具表,没有 executor 字段);
//   「board.X 是否真映射到 kanban_X」现由私域 `selftest_layering` 那侧守。
check(`L0 能力表:看板写闭集 == BOARD_ACTIONS(${BOARD_ACTIONS.length} 个)`,
  JSON.stringify(L0_CAPABILITIES.filter((cap) => cap.id.startsWith("board.")).map((cap) => cap.id).sort())
    === JSON.stringify([...BOARD_ACTIONS].sort()));
// ── 行动面 L1(action-plane §3.1)───────────────────────────────────────────
// `assertActionFlows` 在模块加载时已断言过一次(进程起不来 = 早失败);这里再显式验一遍,
// 是因为**这三条是设计的承重墙**,值得在冒烟输出里看得见:
//   ① 没有落点的行动不许存在 —— 防"聊爽了关掉,系统里什么都没发生";
//   ③ 行动是新入口不是新权限 —— 出口只能是既有 L0 写工具;
//   partner 子集必须真的收窄 —— 目录本身就是权限面。
{
  const writeIds = new Set(L0_CAPABILITIES.filter((c) => c.effect === "write").map((c) => c.id));
  const knownIds = new Set(L0_CAPABILITIES.map((c) => c.id));
  check("行动面:每个行动要么有出口、要么显式 advisory(出口契约)",
    ACTION_FLOWS.every((flow) => flow.commits.length > 0 || flow.advisory === true));
  check("行动面:出口只能是既有 L0 写工具(不新增写权限)",
    ACTION_FLOWS.every((flow) =>
      flow.tools.every((id) => knownIds.has(id))
      && flow.commits.every((id) => writeIds.has(id) && flow.tools.includes(id))));
  check("行动面:direct_commit 只对单出口成立(要选就不是零摩擦)",
    ACTION_FLOWS.every((flow) => !flow.direct_commit || flow.commits.length === 1));
  const partnerFlows = actionFlowsFor("partner", null);
  check("行动面:partner 只拿到记录杂思一项,且拿不到 founder-only 行动",
    partnerFlows.length === 1
    && partnerFlows[0].id === "notebook.capture.fleeting"
    && actionFlowById("idea.appraise", "partner") === null
    && actionFlowById("idea.appraise", "founder") !== null);
  check("行动面:亲和视图置顶(排序而非过滤 —— 换视图不该让行动消失)",
    actionFlowsFor("founder", "projects")[0]?.affinity.includes("projects") === true
    && actionFlowsFor("founder", "projects").length === actionFlowsFor("founder", null).length);
}
// ── 六列看板 + 定时任务(ADR 0083 §3.3 修订 / ADR 0082 §4)────────────────────
{
  const COLS = ["triage", "todo", "ready", "running", "blocked", "done"] as const;
  check("列序与 Hermes 上游一致(不在前端重新定义)",
    JSON.stringify(BOARD_COLUMNS) === JSON.stringify(COLS));
  check("archived / unknown 不成列(退场态与故障态)",
    !(BOARD_COLUMNS as readonly string[]).includes("archived")
    && !(BOARD_COLUMNS as readonly string[]).includes("unknown")
    && (BOARD_CARD_STATUS as readonly string[]).includes("archived"));
  check("triage/todo 是独立状态(不再被归并进 ready)",
    (BOARD_CARD_STATUS as readonly string[]).includes("triage")
    && (BOARD_CARD_STATUS as readonly string[]).includes("todo"));

  const noBoards = { ...raw };
  delete noBoards.boards_detail;
  check("boards_detail 缺席 = 未知(null),不是确认空", buildBoards(noBoards) === null);
  check("boards_detail 已知空 = []", buildBoards({ ...raw, boards_detail: [] })?.length === 0);

  const withBoard: BrainSnapshot = {
    ...raw,
    boards_detail: [{
      board: "demo", cursor: 3,
      columns: {
        triage: [{ id: "t1", title: "待分诊", assignee: null, status: "triage", run_id: null, lease: null }],
        todo: [], ready: [],
        running: [{ id: "n1", title: "在跑", assignee: "dev", status: "in-flight" as never, run_id: "run_opaque", lease: null }],
        blocked: [], done: [],
      },
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: true },
      recent_events: [],
    }],
  };
  const board = buildBoards(withBoard)?.[0];
  check("六列全出(空列也保留 —— 板的形状不该随数据跳动)",
    board != null && COLS.every((col) => Array.isArray(board.columns[col])));
  check("看板卡 run_id 原样透传(写动作守卫要用)",
    board?.columns.running[0]?.run_id === "run_opaque");
  check("越界状态兜成 unknown,不兜进 ready",
    board?.columns.running[0]?.status === "unknown");
  check("truncated 逐列透传", board?.truncated.done === true && board?.truncated.triage === false);
  check("truncated 缺省按已截断处理(漏报『还有更多』的代价更大)",
    buildBoards({ ...withBoard, boards_detail: [{ ...withBoard.boards_detail![0], truncated: undefined as never }] })?.[0]
      ?.truncated.ready === true);

  check("Partner:不可见 board 被裁掉",
    sanitizeBoards(buildBoards(withBoard), new Set(["other"]))?.length === 0);
  check("Partner:源不可达原样透传 null,不谎报成空",
    sanitizeBoards(null, new Set(["demo"])) === null);

  // 定时任务
  const noCron = { ...raw };
  delete noCron.cron;
  check("cron 缺席 = 未知(null),不是确认空", buildCronJobs(noCron) === null);
  check("cron 已知空 = []", buildCronJobs({ ...raw, cron: [] })?.length === 0);
  const cron = buildCronJobs({
    ...raw,
    cron: [{
      id: "j1", name: "反刍", schedule: "0 3 * * *", schedule_display: "每天 03:00",
      enabled: true, state: "曖昧" as never, next_run_at: null, last_run_at: null,
      last_status: null, last_error: null, profile: null, model: null, provider: null,
      skills: [], deliver: null, repeat: null, no_agent: false,
      has_prompt: true, has_script: false,
    }],
  });
  check("cron 越界 state 兜成 unknown", cron?.[0]?.state === "unknown");
  check("cron 契约里没有 prompt/script/workdir 字段(ADR 0082 §4 不可控面)",
    cron != null && !("prompt" in cron[0]) && !("script" in cron[0]) && !("workdir" in cron[0]));
  check("★ Partner 整体看不到定时任务(没有『部分可见』的切法)", sanitizeCronJobs() === null);
}
// ── Tool Manifest / 浮窗零写权限 / Tool Schema / Tool Router 已随 ADR 0088 退役 ──────
// 这四组测的都是 **Panel 本地 Function Calling 循环**的零件:按轮编译 manifest、
// 按 surface(rail/act)构造式收窄写工具、JSON Schema fail-closed、tool call 路由。
// 编排器整体删除后它们没有被测对象了。
//
// ★ 它们守的那些**不变量**并没有消失,只是换了守的地方:
//   · 「浮窗零写权限」→ ADR 0088 规则②(bot 永不执行业务声明写)结构性接管,
//     且 ChatRail 已删除,浮窗这个面本身不存在了;
//   · 「出口只能是既有 L0 写能力」→ 上面『行动面 L1』那组 + `actions/registry.ts`
//     的模块加载期断言;
//   · 「不形成存在性 oracle」「typed ref 归一化」→ 归私域权威侧
//     (`brain-mcp` 的 board/infra 工具自己校验,那才是绕不过去的一层)。

// P6 partner projection: authorization is server-side construction, never frontend hiding.
{
  const scopedSource: CockpitSnapshot = {
    ...snap,
    sources: { projects: { ok: true }, runs: { ok: true }, records: { ok: true }, team: { ok: true } },
    focus: { mainline: "founder secret focus", weekly: ["secret"], notdoing: ["secret"] },
    projects: [{ key: "shared", label: "shared", projects: [
      { slug: "shared-public", title: "Shared", category: "venture", substrate: "t0",
        exposure: "public", board: "shared-public/wi_shared-work", running: 1, blocked: 0, ready: 0,
        area: "founder-secret-area", goals: ["founder-secret-goal"], division: "internal-secret-division",
        attention: { severity: "high", note: "internal" }, instances: [{ kind: "cron", name: "secret-cron", state: "running" }],
        memory_ref: { label: "memory", href: "memory://shared-public" } },
      { slug: "listed-private", title: "Private", category: "venture", substrate: "t0",
        exposure: "private", board: "listed-private/wi_private-work", running: 1, blocked: 0, ready: 0 },
      { slug: "other-public", title: "Other", category: "venture", substrate: "t0",
        exposure: "public", board: "other-public/wi_other-work", running: 1, blocked: 0, ready: 0 },
    ] }],
    messages: [
      { id: "shared", severity: "high", group: "workflow", summary: "shared message",
        evidence_ref: { label: "card", href: "kanban://shared-public/wi_shared-work/1" },
        action_ref: { label: "internal", href: "repo://one-creator/private" }, guide: "internal guide",
        origin: { kind: "project", slug: "shared-public", label: "Shared" } },
      { id: "other", severity: "high", group: "workflow", summary: "other secret",
        evidence_ref: { label: "card", href: "kanban://other-public/wi_other-work/2" },
        origin: { kind: "project", slug: "other-public", label: "Other" } },
    ],
    runs: [
      { source: { authority: "backlog", board: "shared-public/wi_shared-work", card_id: 1, run_id: 11 }, title: "shared run",
        state: "running", holder: "system", native_status: "running", depends_on: [], unlocks: [], last_event: null, evidence: [] },
      { source: { authority: "backlog", board: "other-public/wi_other-work", card_id: 2, run_id: 22 }, title: "other secret",
        state: "running", holder: "system", native_status: "running", depends_on: [], unlocks: [], last_event: null, evidence: [] },
    ],
    workitems: [
      { id: "wi_shared", title: "shared workitem", objective: "shared objective",
        labels: { kind: "security", source: "founder", risk: "high", tags: ["founder-sensitive"] },
        project: { label: "shared-public", href: "project://shared-public" }, goals: [{ label: "secret", href: "goal://secret" }],
        success: ["shared success"], constraints: ["founder-secret-constraint"],
        business_status: "active", execution_state: "running",
        execution_summary: { total: 3, done: 1, running: 1, blocked: 0, ready: 1, complete: true },
        current_roles: [{ label: "dev", href: "agent://dev" }],
        current_hands: [{ label: "cc-core", href: "hand://cc-core" }],
        exceptions: [{ kind: "graph-truncated", count: 1, summary: "founder-secret-guide" }],
        work_unit: { label: "work unit", href: "work://shared-public/wi_shared-work" },
        artifact_index: { label: "artifact", href: "work://shared-public/wi_shared-work/artifact-index.yaml" },
        coordinator_role: { label: "hermes", href: "agent://hermes" },
        required_roles: [{ label: "dev", href: "agent://dev" }],
        allowed_roles: [{ label: "dev", href: "agent://dev" }],
        preferred_hands: [{ label: "cc-core", href: "hand://cc-core" }],
        allowed_hands: [{ label: "cc-core", href: "hand://cc-core" }], workflow: null,
        root_card: { label: "root", href: "kanban://shared-public/wi_shared-work/1" },
        board: "shared-public/wi_shared-work",
        execution_surface: { label: "cockpit", href: "cockpit://workitems/board" },
        created_by: { label: "founder", href: "principal://founder" },
        created_at: "2026-07-28T00:00:00Z", updated_at: "2026-07-28T00:01:00Z" },
      { id: "wi_other", title: "other secret workitem", objective: "other objective",
        project: { label: "other-public", href: "project://other-public" }, goals: null,
        success: null, constraints: null, business_status: "active", execution_state: "pending",
        execution_summary: { total: null, done: null, running: null, blocked: null, ready: null, complete: false },
        current_roles: null, current_hands: null, exceptions: [], work_unit: null,
        artifact_index: null, coordinator_role: null, required_roles: [], allowed_roles: [],
        preferred_hands: [], allowed_hands: [], workflow: null, root_card: null,
        board: "other-public/wi_other-work",
        execution_surface: null, created_by: null, created_at: null, updated_at: null },
    ],
    records: [
      { receipt_id: "shared-record", type: "run", at: "2026-07-28T00:00:00Z", actor: "dev", outcome: "completed",
        targets: [{ label: "shared", href: "project://shared-public" }],
        evidence: [{ label: "card", href: "kanban://shared-public/wi_shared-work/1" }, { label: "repo", href: "repo://secret" }],
        memory: { label: "memory", href: "memory://shared-public" } },
      { receipt_id: "other-record", type: "run", at: "2026-07-28T00:00:00Z", actor: "dev", outcome: "completed",
        targets: [{ label: "other", href: "project://other-public" }], evidence: [] },
    ],
  };
  /*
   * ── ADR 0091:`scopeCockpit()` 已塌成恒等,下面这组断言随之**换了契约** ──────
   *
   * 原来这里验的是 panel 侧那层裁剪:partner 只拿到授权且 public 的项目、
   * Runs/消息/Records 按 board 裁、team/infra/目标/内部慢变量一律不出。
   *
   * **那些关注点没有作废,是换了承载** —— 裁剪回到唯一的一处:私域出快照时按
   * principal 裁(`app/snapshot.py` + `app/http/cockpit_routes.py` 按
   * `(principal, board)` 分键)。panel 这层是同一条规则的第二份实现,
   * 0091 的主旨就是"同一份真相不留第二份实现"。
   *
   * 所以新契约只剩一条,但它很关键:**panel 必须是透传,不是第二个闸。**
   * 哪天有人在 panel 侧又加一层裁剪,下面这条会红 —— 那正是不想要的第二份真相。
   */
  const partner = scopeCockpit(scopedSource, { kind: "partner", id: "alice", projects: ["shared-public"] });
  check("★0091:scopeCockpit 对非创始人也是恒等(panel 透传,不是第二个闸)",
    partner === scopedSource);
  check("★0091:scopeCockpit 对创始人仍是恒等(两条身份走同一条路)",
    scopeCockpit(scopedSource, { kind: "founder", id: "founder" }) === scopedSource);

  // ── 实施计划 W5:归属标记 + 穷举 scoping 表 ────────────────────────────────
  check("W5:partner 能看到共享项目里活的 **created_by**(『只能看不能领』要先看得出这是谁的)",
    partner.workitems?.[0]?.created_by != null);
  check("W5:workItemOwner 从 created_by_ref 取归属(不新增第二个字段)",
    workItemOwner({ created_by: "principal://carter" }) === "carter"
    && workItemOwner({ created_by: "agent://cto" }) === "cto");
  check("W5:取不出归属 → null = 无主(不猜、不兜底成创始人)",
    workItemOwner({ created_by: null }) === null
    && workItemOwner({ created_by: "garbage" }) === null);
  check("W5:无主对谁都不算拥有",
    !ownedBy(null, { kind: "founder", id: "carter" })
    && ownedBy("carter", { kind: "founder", id: "carter" })
    && !ownedBy("carter", { kind: "partner", id: "tseme", projects: [] }));

  // ★ 穷举表:漏一个字段 = 漏一个标签页 = 有人在某页看到别人的东西(且不报错)。
  //   编译期已由 `Record<keyof CockpitSnapshot, …>` 保证不漏;这里再守两条运行期性质。
  const scopeKeys = Object.keys(SNAPSHOT_SCOPE) as (keyof typeof SNAPSHOT_SCOPE)[];
  check("W5:scoping 表覆盖快照的每一个字段(与真实快照对拍,不只是类型上对)",
    Object.keys(scopedSource).every((k) => k in SNAPSHOT_SCOPE)
    && scopeKeys.every((k) => k in scopedSource));
  check("W5:每条规则都写了理由(没理由的规则等于没规则)",
    scopeKeys.every((k) => SNAPSHOT_SCOPE[k].why.trim().length >= 10));
  check("W5:team/infra/infraFindings 是**不分区**档(它们没有 owner)",
    SHARED_FIELDS.slice().sort().join() === "infra,infraFindings,team");
  /*
   * ★ 这条原来验的是「『不分区』不等于『人人可见』—— partner 看不到 team/infra」。
   *
   * ADR 0091 之后 **team / infra 恰恰是「声明期的不分区」的典型**:roster 与基建台账
   * 是共享真相,已认证用户都该看得到(0091 §2)。所以断言翻转为"看得到",
   * 而"不该人人可见"的那些**运行期**资源由私域按 principal 裁 —— 不在这一层。
   */
  check("★0091:team / infra 原样透传(声明期不分区;这里断言的是『没被裁掉』,"
        + "值多少取决于夹具本身)",
    partner.team === scopedSource.team && partner.infra === scopedSource.infra);
}

check("generated_at 透传", snap.generated_at === raw.generated_at);
check("refreshed_by 是枚举值", ["dumper", "manual"].includes(snap.refreshed_by));
check("每个源都带 ok", Object.values(snap.sources).every((s) => typeof s.ok === "boolean"));

{
  const loginCfg: LoginConfig = {
    user: "founder", password: "founder-password", secret: "test-secret", ttlSec: 3600,
    cookieSecure: false, bypass: false,
  };
  const partners = parsePartnerLogins(
    JSON.stringify([{ id: "alice", password: "alice-password", projects: ["shared-public"] }]),
    loginCfg.user,
  );
  const matched = authenticatePrincipal("alice", "alice-password", loginCfg, partners);
  const token = matched ? issuePrincipalSession(matched) : "";
  check("P6:partner 账号登录并从当前服务端配置恢复 scope",
    matched?.principal.kind === "partner"
    && principalFromSession(token, loginCfg, partners)?.kind === "partner"
    && (principalFromSession(token, loginCfg, partners) as { projects?: string[] })?.projects?.[0] === "shared-public");
  check("P6:partner 密码轮换立即吊销旧 session",
    principalFromSession(token, loginCfg, [{ ...partners[0], password: "rotated" }]) === null);
  let badConfig = false;
  try { parsePartnerLogins('[{"id":"alice","password":"x","projects":["../secret"]}]', loginCfg.user); }
  catch { badConfig = true; }
  check("P6:非法 partner scope 启动即 fail-closed", badConfig);
}
check("focus 三段齐全", typeof snap.focus.mainline === "string" && Array.isArray(snap.focus.weekly) && Array.isArray(snap.focus.notdoing));
const withoutRuns = { ...raw };
delete withoutRuns.runs;
check("Runs 缺席 = 未知(null),不是确认空", buildRuns(withoutRuns) === null);
check("Runs 已知空 = []", buildRuns({ ...raw, runs: [] })?.length === 0);
const withoutWorkItems = { ...raw };
delete withoutWorkItems.workitems;
check("WorkItems 缺席 = 未知(null),不是确认空", buildWorkItems(withoutWorkItems) === null);
check("WorkItems 已知空 = []", buildWorkItems({ ...raw, workitems: [] })?.length === 0);

// ── 看板面(Card 层,ADR 0083)────────────────────────────────────────────────
{
  const withoutGraphs = { ...raw };
  delete withoutGraphs.board_graphs;
  check("board_graphs 缺席 = 未知(null),不是确认空", buildBoardGraphs(withoutGraphs) === null);
  check("board_graphs 已知空 = []", buildBoardGraphs({ ...raw, board_graphs: [] })?.length === 0);

  const fixture: BrainSnapshot = {
    ...raw,
    board_graphs: [{
      board: "demo",
      root_id: "c9",
      cards: [
        { id: "c9", title: "根卡", assignee: null, status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "c1", title: "上游", assignee: "dev", status: "running", run_id: "run_opaque", lease: { holder: "dev/cc-core", expires_in_s: 90 }, depth: 1 },
        // 越界状态:Brain 侧应已归并,这里是纵深 —— 不信上游,也不猜
        { id: "c2", title: "怪状态", assignee: null, status: "in-progress" as never, run_id: null, lease: null, depth: 1 },
      ],
      links: [
        { parent: "c1", child: "c9" },
        { parent: "cX", child: "c9" },   // 悬空边:两端必须都在图里
      ],
      truncated: true,
    }],
  };
  const graphs = buildBoardGraphs(fixture);
  const graph = graphs?.[0];
  check("看板图:节点/根/板透传", graph?.root_id === "c9" && graph?.board === "demo" && graph?.cards.length === 3);
  check("看板图:run_id 原样透传(run-id 守卫要用)",
    graph?.cards.find((c) => c.id === "c1")?.run_id === "run_opaque");
  check("看板图:run_id 缺失 = null 不是 0",
    graph?.cards.find((c) => c.id === "c9")?.run_id === null);
  check("看板图:depth 保真(前端靠它分层)",
    graph?.cards.find((c) => c.id === "c1")?.depth === 1);
  check("看板图:越界状态兜成 unknown,不兜进 ready",
    graph?.cards.find((c) => c.id === "c2")?.status === "unknown");
  check("看板图:悬空边被丢弃(不画指向虚空的线)",
    graph?.links.length === 1 && graph.links[0].parent === "c1");
  check("看板图:truncated 原样出境(必须让人看见图不全)", graph?.truncated === true);
  check("看板图:正文字段不出境", !JSON.stringify(graph ?? {}).includes("body"));

  // Partner 裁剪:判据是 board 归属,与 runs 同法
  check("Partner:不可见 board 的图被裁掉",
    sanitizeBoardGraphs(graphs, new Set(["other"]))?.length === 0);
  check("Partner:可见 board 的图保留",
    sanitizeBoardGraphs(graphs, new Set(["demo"]))?.length === 1);
  check("Partner:源不可达(null)原样透传,不谎报成空",
    sanitizeBoardGraphs(null, new Set(["demo"])) === null);

  const detail = buildBoardCardDetail({
    id: "c1", title: "上游", assignee: "dev", status: "running", run_id: "run_opaque",
    lease: { holder: "dev/cc-core", expires_in_s: 90 },
    body: "只按需返回的正文", result: null,
    parents: [{ id: "p1", result: "完成" }],
    comments: [{ author: "qa", body: "请补负例" }],
    attachments: [{ filename: "report.txt", content_type: "text/plain", size: 12 }],
    context: "SHOULD-NOT-LEAK", created_by: "SHOULD-NOT-LEAK", skills: ["secret"],
  });
  check("卡详情:正文与 run-id 从按需响应保真", detail?.body === "只按需返回的正文" && detail.run_id === "run_opaque");
  check("卡详情:只出契约闭集,worker context/saga marker/skills 不出境",
    detail != null && !JSON.stringify(detail).includes("SHOULD-NOT-LEAK")
    && !Object.hasOwn(detail, "context") && !Object.hasOwn(detail, "created_by"));
  check("卡详情:畸形/错误响应 fail-closed",
    buildBoardCardDetail({ error: "private path" }) === null
    && buildBoardCardDetail({ title: "missing id" }) === null);
  const scopedGraphSnapshot: CockpitSnapshot = { ...snap, board_graphs: graphs };
  check("卡详情:只有当前 principal 已裁剪图中的精确 board/card 可按需读取",
    boardCardVisible(scopedGraphSnapshot, "demo", "c1")
    && !boardCardVisible(scopedGraphSnapshot, "other", "c1")
    && !boardCardVisible(scopedGraphSnapshot, "demo", "c10"));

  const complete = acceptBoardAction({
    action: "board.complete", board: "demo", task_id: "c1", result: "done",
    expected_run_id: "run_opaque",
  });
  check("看板直写:complete 严格校验后映射唯一 kanban 工具",
    complete.ok && boardActionToolCall(complete.value).tool === "kanban_complete"
    && boardActionToolCall(complete.value).args.expected_run_id === "run_opaque");
  check("看板直写:退役的自由评论动作 fail-closed",
    !acceptBoardAction({
      action: "board.comment", board: "demo", task_id: "c1", body: "note",
    }).ok);
  check("看板直写:complete/block 缺 run-id 与未知字段 fail-closed",
    !acceptBoardAction({ action: "board.complete", board: "demo", task_id: "c1", result: "done" }).ok
    && !acceptBoardAction({ action: "board.block", board: "demo", task_id: "c1", reason: "x" }).ok
    && !acceptBoardAction({ action: "board.cancel", board: "demo", task_id: "c1", force: true }).ok
    && !acceptBoardAction({ action: "board.cancel", board: "demo", task_id: "c1" }).ok);
  const cancel = acceptBoardAction({
    action: "board.cancel", board: "demo", task_id: "c1", reason: "目标已撤销",
  });
  check("看板直写:作废理由穿透到 kanban_cancel",
    cancel.ok && boardActionToolCall(cancel.value).tool === "kanban_cancel"
    && boardActionToolCall(cancel.value).args.reason === "目标已撤销");
}

if (raw.workitems?.length) {
  const workitems = buildWorkItems(raw);
  check("WorkItem ID opaque 透传且业务/执行状态分离",
    workitems?.[0].id === raw.workitems[0].id
    && workitems[0].business_status === raw.workitems[0].business_status
    && workitems[0].execution_state === raw.workitems[0].execution_state);
  check("WorkItem labels 从业务投影原样进入 read-model",
    workitems?.[0].labels?.kind === raw.workitems[0].labels.kind);
  check("WorkItem root graph 聚合与 Hand 不可知语义保真",
    workitems?.[0].execution_summary.total === raw.workitems[0].execution_summary.total
    && workitems?.[0].current_hands === null);
}

// Founder WorkItem creation is one typed business command; Hermes binds its root Card.
{
  const creationSnapshot: CockpitSnapshot = {
    ...snap,
    areas: [{
      slug: "amplifier", title: "放大", why: "持续放大个体产出。", standard: "有效带宽持续提高。",
      budget: 100, actual_share: null, mismatch: null, level: null, status: "active",
      objects: ["WorkItem"], objects_backed: true, goals: [], projects: ["one-creator"],
    }],
    projects: [{ key: "os", label: "OS", projects: [{
      slug: "one-creator", title: "One-Creator", category: "os", substrate: "t0",
      running: 0, blocked: 0, ready: 0,
    }] }],
  };
  const draft = {
    request_id: "12345678-1234-4234-9234-123456789abc",
    title: "Create WorkItem entry",
    objective: "Prove Cockpit creates one coarse Brain-owned WorkItem.",
    project_ref: "project://one-creator",
    goal_refs: [],
    success_criteria: ["WorkItem appears in the authoritative projection"],
    constraints: ["Backlog remains the only Card/DAG authority"],
    labels: {
      kind: "feature", intent: "build", source: "founder", impact: "high",
      urgency: "soon", risk: "low", horizon: "this-cycle", tags: ["cockpit"],
    },
    execution_policy: {
      coordinator_role_ref: "agent://dev",
      required_role_refs: ["agent://dev"], allowed_role_refs: ["agent://dev"],
      preferred_hand_refs: [], allowed_hand_refs: [], workflow_ref: null,
    },
  };
  const accepted = acceptWorkItemCreate(creationSnapshot, draft);
  check("WorkItem:受控 founder 草案通过", accepted.ok);
  if (accepted.ok) {
    const call = workItemToolCall(
      accepted.value,
      approvalArgs(`records://approval:cockpit:workitem:${draft.request_id}`, "cockpit:workitem"),
    );
    check("WorkItem:唯一写路径是 workitem_create,执行约束原样透传",
      call.tool === "workitem_create"
      && call.args.request_id === draft.request_id
      && (call.args.execution_policy as Record<string, unknown>).coordinator_role_ref === "agent://dev");
    check("WorkItem:确认后写调用携带 durable approval ref",
      call.args.approval_ref === `records://approval:cockpit:workitem:${draft.request_id}`
      && call.args.approval_choice === "once"
      && call.args.approval_source === "cockpit:workitem");
  }
  check("WorkItem:epic 不会混入 kind",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, labels: { ...draft.labels, kind: "epic" } }).ok);
  check("WorkItem:未知项目 fail-closed",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, project_ref: "project://unknown" }).ok);
  check("WorkItem:未知 Role fail-closed",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, execution_policy: {
      ...draft.execution_policy, coordinator_role_ref: "agent://unknown",
    } }).ok);
  const result = workItemResult({ ok: true, workitem: { id: "wi_opaque", status: "active" } });
  check("WorkItem:只向 Web 返回 opaque id 与业务状态", result.ok
    && result.value.id === "wi_opaque" && result.value.business_status === "active");

  const projectDraft = {
    slug: "new-project",
    title: "New Project",
    content: "Own one bounded outcome and route matching work here.",
    area: "amplifier",
    category: "lab",
    goals: [],
  };
  const acceptedProject = acceptProjectCreate(creationSnapshot, projectDraft);
  check("Project create wrapper:产出既有 project intent",
    acceptedProject.ok && acceptedProject.value.target === "project" && acceptedProject.value.slug === "new-project");
  check("Project create wrapper:拒绝覆盖已有 slug",
    !acceptProjectCreate(creationSnapshot, { ...projectDraft, slug: "one-creator" }).ok);
  check("Project create wrapper:拒绝未知字段与控制器",
    !acceptProjectCreate(creationSnapshot, { ...projectDraft, exposure: "public" }).ok);
  check("Project create wrapper:拒绝未知 Area 与 Goal",
    !acceptProjectCreate(creationSnapshot, { ...projectDraft, area: "unknown" }).ok
    && !acceptProjectCreate(creationSnapshot, { ...projectDraft, goals: ["unknown"] }).ok);
}
{
  const runs = buildRuns({
    ...raw,
    runs: [
      { board: "one-creator", card_id: 10, run_id: 101, title: "外部运行", assignee: "dev",
        status: "running", holder: "external", depends_on: [7], unlocks: [11],
        last_event: { id: 41, kind: "status", created_at: "2026-07-28T01:00:00+08:00" } },
      { board: "one-creator", card_id: 11, run_id: null, title: "系统待调度", assignee: "cto",
        status: "ready", holder: "system", depends_on: [], last_event: null },
      { board: "one-creator", card_id: 12, run_id: null, title: "等待人输入", assignee: "architect",
        status: "blocked", holder: "human", depends_on: [10], last_event: null },
    ],
  });
  check("Runs holder → 人分辨率状态确定性映射",
    runs?.map((run) => run.state).join("|") === "waiting_external|running|needs_human");
  check("Runs 保留 Hermes 整数 id / 依赖 / 证据回链",
    runs?.[0].source.run_id === 101
    && runs[0].depends_on[0] === 7
    && runs[0].unlocks[0] === 11
    && runs[0].evidence[0].href === "kanban://one-creator/10");
}
const withoutRecords = { ...raw };
delete withoutRecords.records;
check("Records 缺席 = 未知(null),不是确认空", buildRecords(withoutRecords) === null);
check("Records 已知空 = []", buildRecords({ ...raw, records: [] })?.length === 0);
{
  const records = buildRecords({
    ...raw,
    records: [{
      schema_version: 1,
      receipt_id: "cmd-001",
      type: "change",
      timestamp: "2026-07-28T10:00:00+08:00",
      actor: "cockpit",
      target_refs: ["goal://north-star"],
      outcome: "applied",
      evidence_refs: ["intent://it-001"],
      memory_ref: "memory://one-creator",
    }],
  });
  check("Records 只投影索引与语义引用",
    records?.[0].receipt_id === "cmd-001"
    && records[0].targets[0].href === "goal://north-star"
    && records[0].evidence[0].href === "intent://it-001"
    && records[0].memory?.href === "memory://one-creator");
  const workitemRecords = buildRecords(raw)?.filter((record) => record.type === "workitem") ?? [];
  check("WorkItem receipt 透传 business/project target 与 Artifact ref",
    workitemRecords.length === 1
    && workitemRecords[0].outcome === "accepted"
    && workitemRecords[0].targets.some((ref) => ref.href.startsWith("workitem://"))
    && workitemRecords[0].evidence.some((ref) => ref.href.startsWith("work://")));
}

check(
  "messages 已按 severity desc 预排",
  snap.messages.every((m, i) => i === 0 || RANK[snap.messages[i - 1].severity] >= RANK[m.severity]),
);
check("每条消息守四字段之必填两项", snap.messages.every((m) => m.id && m.summary && m.evidence_ref));
check(
  "消息 severity/group 都在枚举内",
  snap.messages.every(
    (m) =>
      ["critical", "high", "info", "ok"].includes(m.severity) &&
      ["decision", "digest", "workflow", "infra", "cost"].includes(m.group),
  ),
);

// ── Notebook「③ 觉」:检测残留,不是定时催(action-plane §8.2)──────────────
{
  const withInbox = (files: string[]): CockpitSnapshot =>
    project({ ...raw, learning: { ...raw.learning, notebook: files.map((name) => ({ name })) } }, []);
  const inboxOf = (s: CockpitSnapshot) => s.messages.find((m) => m.id === "notebook-inbox-backlog");

  const few = withInbox(["inbox/a.md", "inbox/b.md", "knowledge/x.md"]);
  check("笔记积压未过阈值 → 不发消息(弱信号不许抢注意力)", inboxOf(few) === undefined);

  const many = withInbox([
    "inbox/a.md", "inbox/b.md", "inbox/c.md", "inbox/d.md", "inbox/e.md",
    "knowledge/x.md", "growth/y.md",
  ]);
  const msg = inboxOf(many);
  check("笔记积压过阈值 → 一条 info/digest 消息,且只数 inbox/ 下的",
    msg !== undefined
    && msg.severity === "info"
    && msg.group === "digest"
    && msg.summary.includes("5")
    && msg.origin?.kind === "notebook"
    && msg.origin.slug === "notebook");
  check("笔记积压消息可就地行动(action_ref 指回行动面)",
    msg?.action_ref?.href === "/?v=act" && msg.evidence_ref.href.startsWith("notebook://"));

  // 不可达 ≠ 空:拿"0 条积压"冒充"查过了没有积压"就是在编事实。
  const dark = project({ ...raw, learning: { ...raw.learning, notebook: null as never } }, []);
  check("笔记源不可达 → 不编造积压消息", inboxOf(dark) === undefined);

  const archived = project({
    ...raw,
    projects: [
      ...(raw.projects ?? []).filter((entry) => entry.slug !== "notebook-manager"),
      {
        slug: "notebook-manager", title: "Notebook Manager", category: "knowledge",
        area: "learning", goals: ["weekly-intake"], exposure: "public", remote: false,
        board: "notebook-manager", status: "archived",
      },
    ],
    boards: { ...(raw.boards ?? {}), "notebook-manager": {
      running: ["legacy"], blocked: [], ready: [],
    } },
  }, []);
  const liveProjects = archived.projects.flatMap((group) => group.projects.map((entry) => entry.slug));
  check("archived Notebook Manager 仅作 tombstone，不进项目导航/Board",
    !liveProjects.includes("notebook-manager"));
  check("archived Notebook Manager 不进 Area/Goal 活跃项目映射",
    archived.areas.every((area) => !area.projects.includes("notebook-manager"))
    && archived.goals.every((goal) => !goal.projects.includes("notebook-manager")));
}

check(
  "项目卡字段齐全",
  snap.projects.every((g) =>
    g.projects.every(
      (p) =>
        p.slug &&
        typeof p.category === "string" &&
        ["t0", "t1", "t2"].includes(p.substrate) &&
        // ★ B5 之后计数是 `number | null` —— null 是**合法且必要**的取值(拿不到)。
        //   这里只要求"要么三个都是整数,要么三个都是 null":
        //   你不可能"知道 running 却不知道 blocked",混着出现说明投影逻辑漏了一支。
        ([p.running, p.blocked, p.ready].every((n) => Number.isInteger(n)) ||
          [p.running, p.blocked, p.ready].every((n) => n === null)),
    ),
  ),
);

{
  const resourceSnap: BrainSnapshot = {
    ...raw,
    projects: [{
      slug: "one-creator",
      title: "One Creator",
      category: "os",
      substrate: "t2",
      remote: true,
      exposure: "private",
      description: "OC 本体",
    }],
    memory: {
      global: [],
      projects: [{ slug: "one-creator", scope: "project", bytes: 10,
                   ref: "memory://project/one-creator" }],
      current: null,
    },
    desk: { root_ref: "desk://founder/", entries: [], truncated: false },
    storage: { available: false, stale: false, generated_at: null, age_seconds: null,
      ok: null, items: {}, summary: { total: 9, healthy: 0, unhealthy: 0, unavailable: 9 } },
    learning: {
      ...raw.learning,
      resources: [
        { scope: "common", path: "resources/tools/playwright.md", ref: "resource://common/tools/playwright.md" },
        { scope: "project", project: "one-creator", path: "projects/one-creator/resources/deploy.md", ref: "resource://project/one-creator/resources/deploy.md" },
        { scope: "project", project: "other", path: "projects/other/resources/secret.md" },
      ],
    },
  };
  const projected = project(resourceSnap, []).projects.flatMap((g) => g.projects)[0];
  check("项目详情从 Memory Authority 索引拿到稳定 ref",
    projected.memory_refs?.map((r) => r.href).join("|") ===
      "memory://project/one-creator");
  check("项目详情拿到 resource 索引且不串项目",
    !!projected.resource_refs
    && projected.resource_refs.some((r) => r.href === "resource://common/tools/playwright.md")
    && projected.resource_refs.some((r) => r.href === "resource://project/one-creator/resources/deploy.md")
    && !projected.resource_refs.some((r) => r.href.includes("secret")));
}

check("团队 roles 是整数", Number.isInteger(snap.team.roles));

// ── 看板按项目切(brief B5)—— 「拿不到」必须是 null,不是 0 ────────────────────
// 这是全套里最容易被悄悄改坏的一段:把 null 写成 0,类型不会报错、页面不会崩,
// 只有 project-learner 会照着一个不存在的 0 开方,而它开的方创始人会真的照做。
// 四条分支各测一次。契约缺失不再回落旧 pipeline:那会把整仓计数冒充成单项目事实。
{
  const withBoards = JSON.parse(JSON.stringify(raw)) as BrainSnapshot;
  withBoards.projects = [
    { slug: "has-board", board: "b1", remote: false, exposure: "private" },
    { slug: "absent-board", board: "b-missing", remote: false, exposure: "private" },
  ];
  withBoards.boards = {
    b1: { running: ["1", "2"], blocked: ["3"], ready: [], oldest_blocked_at: null, last_move_at: null },
  };
  const cards = (s: BrainSnapshot) =>
    Object.fromEntries(project(s, []).projects.flatMap((g) => g.projects).map((p) => [p.slug, p]));

  const c1 = cards(withBoards);
  check(
    "① 板在快照里 → 计数取该板自己的(不是整仓的)",
    c1["has-board"]?.running === 2 && c1["has-board"]?.blocked === 1 && c1["has-board"]?.ready === 0,
  );
  check(
    "★ ready 真的是 0 时就该是 0 —— null 不许滥用到\"确实为空\"上",
    c1["has-board"]?.ready === 0,
  );
  check(
    "② 板不在快照里 → 三个计数全 null(不是 0)",
    c1["absent-board"]?.running === null &&
      c1["absent-board"]?.blocked === null &&
      c1["absent-board"]?.ready === null,
  );

  const unreachable = JSON.parse(JSON.stringify(withBoards)) as BrainSnapshot;
  unreachable.boards = null;
  const c2 = cards(unreachable);
  check(
    "③ 看板整体不可达(boards=null)→ 全 null",
    Object.values(c2).every((p) => p.running === null && p.blocked === null && p.ready === null),
  );

  const missingContract = JSON.parse(JSON.stringify(withBoards)) as BrainSnapshot;
  delete (missingContract as { boards?: unknown }).boards;
  missingContract.projects = [
    { slug: "mine", board: withBoards.work_pipeline?.board ?? undefined, remote: false, exposure: "private" },
    { slug: "not-mine", board: "somewhere-else", remote: false, exposure: "private" },
  ];
  const c3 = cards(missingContract);
  check(
    "④ boards 契约缺失 → 所有项目计数均为 null,绝不借整仓 pipeline",
    Object.values(c3).every((project) => project.running === null && project.blocked === null && project.ready === null),
  );
}

// ── 两个海拔(ADR 0076)—— 用**合成快照**测,因为 fixture 未必带这两层 ──────────
// 这一组盯的是"配额住领域、定义信息随对象出境"这条裁决:budget 不得挪回 goal,
// why/standard/success 则必须贯通到对象 read-model。
{
  const twoTier = JSON.parse(JSON.stringify(raw)) as BrainSnapshot;
  twoTier.areas = [
    { slug: "venture", title: "创业变现", why: "验证真实外部价值", standard: "每季有一条收钱线", budget: 50, status: "active", objects: ["Signal", "Idea"] },
    { slug: "health", title: "健康精力", why: "维持生产资料", standard: "精力可持续", budget: 0, status: "active", objects: ["Metric"] },
    { slug: "old", title: "已归档域", why: "历史负责面", standard: "只读归档", budget: 0, status: "archived" },
  ];
  twoTier.goals = [
    { slug: "first-3-users", title: "拿到 3 个外部真实用户", why: "证伪产品命题", area: "venture", horizon: "2026-Q4", success: ["3 个真实用户"], status: "active" },
    { slug: "stale", title: "早该复盘的目标", why: "验证过期复盘", area: "venture", horizon: "2000-Q1", success: ["完成复盘"], status: "active" },
    { slug: "won", title: "已达成", why: "验证完成态", area: "venture", horizon: "2026-Q1", success: ["已经达成"], status: "done" },
  ];
  twoTier.projects = [
    { slug: "monge-ai", remote: true, exposure: "private", area: "venture", goals: ["first-3-users"] },
    { slug: "loose", remote: false, exposure: "private" },
  ];
  const t = project(twoTier, []);

  check("领域卡投影出来了", t.areas.length === 3);
  check("目标卡投影出来了", t.goals.length === 3);
  check(
    "★ 配额只在领域上 —— 目标卡不得再出现 budget/份额字段",
    t.goals.every((g) => !("budget" in g) && !("actual_share" in g) && !("mismatch" in g)),
  );
  check("领域卡持有配额", t.areas.every((a) => Number.isInteger(a.budget)));
  check(
    "领域定义信息进入对象 read-model",
    t.areas.find((a) => a.slug === "venture")?.why === "验证真实外部价值" &&
      t.areas.find((a) => a.slug === "venture")?.standard === "每季有一条收钱线",
  );
  check(
    "目标定义信息进入对象 read-model",
    t.goals.find((g) => g.slug === "first-3-users")?.why === "证伪产品命题" &&
      t.goals.find((g) => g.slug === "first-3-users")?.success?.[0] === "3 个真实用户",
  );
  check(
    "★ 份额/错配一律私域算 —— 公网这层只许给 null,绝不自己算",
    t.areas.every((a) => a.actual_share === null && a.mismatch === null && a.level === null),
  );
  check("目标归到领域下", t.areas.find((a) => a.slug === "venture")?.goals.length === 3);
  check("项目归到领域下", t.areas.find((a) => a.slug === "venture")?.projects.length === 1);
  check("过期目标本地就能判出来(不依赖快照计算)", t.goals.find((g) => g.slug === "stale")?.horizon_expired === true);
  check("未过期的不误报", t.goals.find((g) => g.slug === "first-3-users")?.horizon_expired === false);
  check(
    "领域把下辖的过期目标顶成 high",
    t.areas.find((a) => a.slug === "venture")?.attention?.severity === "high",
  );
  check(
    "声明了一等对象却没项目 = 一张 gap 卡",
    t.areas.find((a) => a.slug === "health")?.objects_backed === false,
  );
  check(
    "有项目的域不算空转",
    t.areas.find((a) => a.slug === "venture")?.objects_backed === true,
  );
  check("归档域不产生 attention", t.areas.find((a) => a.slug === "old")?.attention === undefined);
  check(
    "无 area 的项目自成一组「未归属」,不硬塞进某个域",
    t.projects.some((g) => g.key === "未归属" && g.projects.some((p) => p.slug === "loose")),
  );
  check(
    "项目分组键 = 领域 slug,label = 领域标题",
    t.projects.find((g) => g.key === "venture")?.label === "创业变现",
  );

  const missingDefinition = JSON.parse(JSON.stringify(twoTier)) as BrainSnapshot;
  delete (missingDefinition.areas![0] as { why?: string }).why;
  let rejectedMissingDefinition = false;
  try {
    project(missingDefinition, []);
  } catch {
    rejectedMissingDefinition = true;
  }
  check("Area/Goal 定义字段缺失直接拒绝,不编译降级对象", rejectedMissingDefinition);

  // Area 源失败 → 领域层明确不可用,不拿 Goal 拼单层兼容页
  const noArea = JSON.parse(JSON.stringify(twoTier)) as BrainSnapshot;
  delete noArea.areas;
  noArea.sources.areas = { ok: false };
  check("Area 源失败 → 返回 [],由 UI 显示不可用", project(noArea, []).areas.length === 0);
}

check(
  "基建 category 已归一为中文枚举",
  snap.infra.every((g) => ["机器", "硬件", "手", "机制", "账号"].includes(g.category)),
);
check(
  "能力原子两组字段同构",
  snap.infra.every((g) =>
    g.items.every(
      (i) =>
        i.name &&
        typeof i.presence === "boolean" &&
        ["ok", "red", "skip"].includes(i.health) &&
        typeof i.critical === "boolean",
    ),
  ),
);

// 安全不变式:投影不得放大权限。快照是 metadata-only,投影后同样不许出现正文/私域路径。
const serialized = JSON.stringify(snap);
check("不含私域绝对路径", !/\/home\/[a-z-]+\/|C:\\\\Users\\\\/.test(serialized));
check("不含疑似凭据字段", !/"(api[_-]?key|secret|token|password)"\s*:/i.test(serialized));

// 兜底消毒本身要被测:上一条现在靠它才绿,那它就必须有自己的回归测试,
// 否则哪天有人"顺手简化"掉 redact(),上一条会静默地重新依赖上游干净 —— 而上游已经脏过两次。
//
// ★ 夹具用**虚构用户名**(2026-08-03)。原来这里写的是真实开发者的家目录,
//   而本文件会被发布到公网镜像仓 —— 于是「证明我们会抹掉宿主用户名」的那条测试,
//   自己把宿主用户名和完整工作区布局漏了出去。断言力度不变,泄漏面没了。
{
  const dirty = JSON.parse(JSON.stringify(raw)) as BrainSnapshot;
  dirty.sources = {
    ...dirty.sources,
    memory: { ok: false, error: "FileNotFoundError: 记忆根不存在:/home/example-user/workspace/one-creator/hermes-home/memories" },
  } as BrainSnapshot["sources"];
  const cleaned = JSON.stringify(project(dirty, []));
  check("兜底消毒:抹掉宿主用户名与路径前缀", !cleaned.includes("/home/example-user"));
  check("兜底消毒:保留末两段(别把信号也消毒掉)", cleaned.includes("hermes-home/memories"));
}

// ── bot 层已随 ADR 0088 整体退役 ────────────────────────────────────────────
// 这里原有约 300 行,测的是 **Panel 自持的 Function Calling 循环**:上下文编译消毒、
// jumps 采纳、provider stub、BotRun 状态机、工具 manifest 收窄、schema 校验、模型配额。
// 那套东西整体删除后,它们不是「暂时注释掉」,是**没有被测对象了**。
//
// 中继那条路的契约测在私域:`brain-mcp/tests/selftest_agent_relay.py`(52 项,
// 含跨语言闭集对齐);浏览器那一跳由 `web/e2e` 覆盖。
//
// ★ 刻意**保留**在下面的:登录会话/节流(与 bot 无关的准入面)、Records 写链的
//   持久化与重试凭证(业务回执,不随 bot 走)、consult 早失败闸、intent MCP wrapper。

// Records 写链:业务回执只编成 metadata,索引失败不能反写业务成功,只能给可验证的重试凭证。
{
  const secret = Buffer.alloc(32, 7);
  const mutation = intentRecord(
    { id: "it-1", target: "goal", op: "upsert", slug: "north-star", scope: "project", content: "why",
      title: null, category: null, division: null, area: "venture", submitted_at: "2026-07-28T10:01:00+08:00" },
    [{ href: "repo://one-creator/oc_app/domains/goal/infrastructure/declaration_data/goals.yaml" }],
  );
  const recorded = await persistRecord(mutation, secret, async () => ({ ok: true, ref: "records://it-1" }));
  check("Records:私域确认稳定 ref 才算 recorded", recorded.state === "recorded");
  const pending = await persistRecord(mutation, secret, async () => { throw new Error("brain unavailable"); });
  check("Records:索引失败返回同 ID 可重试,不改业务结果",
    pending.state === "pending" && pending.receipt_id === mutation.receipt_id && pending.detail === "brain unavailable");
  if (pending.state === "pending") {
    check("Records:重试 token 绑定精确 record",
      verifyRecordRetry(secret, pending.retry_token, pending.record)
      && !verifyRecordRetry(secret, pending.retry_token, { ...pending.record, outcome: "failed" }));
    check("Records:重签结果稳定", signRecordRetry(secret, pending.record) === pending.retry_token);
  }

  check("Records:memory 来源只接受稳定 records ref",
    acceptRecordSource("records://run:one-creator:17").ok
    && !acceptRecordSource("https://evil.test/?token=secret").ok
    && !acceptRecordSource("records://run:one-creator:17?secret=x").ok);
  const linkedMemory = intentRecord(
    { id: "it-memory", target: "memory", op: "upsert", slug: "one-creator", scope: "project",
      content: "结论", title: null, category: null, division: null, area: null,
      submitted_at: "2026-07-28T10:03:00+08:00" },
    [{ href: "brain-mcp://memory/one-creator" }, { href: "records://run:one-creator:17" }],
  );
  check("Records:memory 回执保留原 Run receipt 证据",
    linkedMemory.evidence_refs.includes("records://run:one-creator:17"));
}

// 登录会话:签名/过期/篡改/节流。这些分支在浏览器里手点是测不出来的 ——
// 而它们恰恰是"锁装了等于没装"最容易发生的地方。
{
  const cfg: LoginConfig = {
    user: "founder",
    password: "smoke-only-not-a-real-password",
    secret: "",
    ttlSec: 3600,
    cookieSecure: true,
    bypass: false,
  };

  check("登录:用户名+密码都对才过", credentialsOk("founder", cfg.password, cfg));
  check("登录:密码错不过", !credentialsOk("founder", "wrong", cfg));
  check("登录:用户名错不过(密码对也不行)", !credentialsOk("someone", cfg.password, cfg));
  check("登录:只配一半 = 没启用", !loginEnabled({ ...cfg, password: "" }) && !loginEnabled({ ...cfg, user: "" }));
  check("登录:配齐了就启用", loginEnabled(cfg));

  // 测试绕过开关:它必须把登录整条腿关掉,而不是造出"说要登录但不校验"的矛盾态。
  check("绕过:开着时登录整个不存在", !loginEnabled({ ...cfg, bypass: true }));

  const token = issueSession(cfg);
  check("会话:自签自验通过", sessionUser(token, cfg) === "founder");
  check("会话:改一个字符即失效", sessionUser(token.slice(0, -1) + (token.endsWith("A") ? "B" : "A"), cfg) === null);
  check("会话:去掉签名段即失效", sessionUser(token.split(".")[0], cfg) === null);
  check("会话:空 token 即失效", sessionUser(null, cfg) === null && sessionUser("", cfg) === null);

  // 密钥派生自密码 → 改密码/改用户名 = 存量会话全部作废,不需要任何会话表
  check("会话:改密码即吊销存量会话", sessionUser(token, { ...cfg, password: "rotated" }) === null);
  check("会话:改用户名即吊销存量会话", sessionUser(token, { ...cfg, user: "someone-else" }) === null);
  check("会话:过期即失效", sessionUser(token, { ...cfg, ttlSec: 0 }) === null);

  // ── 私域用户表背书的会话(实施计划 W0/W1)─────────────────────────────────
  //
  // 与上面那条 env 腿并列。差别只有两处,但都要紧:
  //  ① payload 里多了 `r`(role)与 `e`(session_epoch)—— 前者省掉每请求问一次大脑,
  //     后者是**踢人**的判据(会话仍零状态,不建会话表);
  //  ② **不比对 `cfg.user`** —— 那是单用户时代的产物,多用户下再比就只有一个人能登录。
  {
    const carter = { id: "carter", role: "owner" as const, session_epoch: 3 };
    const tseme = { id: "tseme", role: "member" as const, session_epoch: 1 };
    const projects = (id: string) => (id === "tseme" ? ["monge-ai"] : []);

    const ct = issueBrainSession(carter, cfg);
    const parsed = brainPrincipalFromSession(ct, cfg, projects);
    check("用户表会话:验签后还原出 principal",
      parsed?.principal.kind === "founder" && parsed?.principal.id === "carter");
    check("用户表会话:epoch 一并还原(踢人靠它)", parsed?.epoch === 3);

    const tt = issueBrainSession(tseme, cfg);
    const tparsed = brainPrincipalFromSession(tt, cfg, projects);
    check("用户表会话:member → partner,且带上授权项目",
      tparsed?.principal.kind === "partner"
      && (tparsed?.principal as { projects: string[] }).projects[0] === "monge-ai");

    check("★ 用户表会话:名字与 env 里配的那个不同,照样过 —— 否则多用户只有一个人能登录",
      brainPrincipalFromSession(tt, cfg, projects) !== null && cfg.user !== "tseme");

    check("用户表会话:改一个字符即失效",
      brainPrincipalFromSession(ct.slice(0, -1) + (ct.endsWith("A") ? "B" : "A"), cfg, projects) === null);
    check("用户表会话:过期即失效",
      brainPrincipalFromSession(ct, { ...cfg, ttlSec: 0 }, projects) === null);
    check("用户表会话:改密钥即全部作废",
      brainPrincipalFromSession(ct, { ...cfg, secret: "rotated" }, projects) === null);
    check("用户表会话:缺 role/epoch 的旧格式 payload 不被接受(不猜身份)",
      sessionClaims(issueSession(cfg), cfg) === null);

    // 角色映射是 1:1 的,不新增第三套词汇
    check("角色映射:owner↔founder / member↔partner 双向自洽",
      roleToKind("owner") === "founder" && roleToKind("member") === "partner"
      && kindToRole("founder") === "owner" && kindToRole("partner") === "member");
  }

  // ── 隧道发出的头(实施计划 W1)────────────────────────────────────────────
  {
    const base = { brainUrl: "http://127.0.0.1:8932", token: "", timeoutMs: 1000 };
    check("隧道:带 principal 时发 x-oc-principal",
      _headersFor({ ...base, principal: "carter" })["x-oc-principal"] === "carter");
    check("★ 隧道:无 principal 时**不发**这个头(空串与不发是两回事,审计要能对账)",
      _headersFor(base)["x-oc-principal"] === undefined);
    check("隧道:空串 principal 也不发",
      _headersFor({ ...base, principal: "" })["x-oc-principal"] === undefined);
    check("隧道:头是从零构造的,不透传客户端任何东西(故无需先剥一道)",
      Object.keys(_headersFor(base)).every((k) => ["accept", "content-type", "authorization", "x-oc-principal"].includes(k)));
  }

  check("cookie:能从多值头里挑出会话", cookieFrom(`theme=dark; ${SESSION_COOKIE}=${token}; x=1`, SESSION_COOKIE) === token);
  check("cookie:同前缀的别名不许误命中", cookieFrom(`${SESSION_COOKIE}_other=nope`, SESSION_COOKIE) === null);
  check("cookie:HttpOnly+SameSite+Secure 一个都不少", ["HttpOnly", "SameSite=Strict", "Secure"].every((a) => sessionCookie(token, cfg).includes(a)));
  check("cookie:本机 http 调试才去掉 Secure", !sessionCookie(token, { ...cfg, cookieSecure: false }).includes("Secure"));
  check("cookie:登出把 cookie 立即作废", clearedCookie(cfg).includes("Max-Age=0"));

  // 节流只数失败、成功清零,且**不设全局闸** —— 全局闸会让攻击者拿注定失败的请求把人锁在门外。
  const th = createLoginThrottle(3, 60_000);
  const t1 = 2_000_000;
  th.fail("ip-a", t1);
  th.fail("ip-a", t1 + 1);
  check("节流:未到上限仍放行", th.blockedFor("ip-a", t1 + 2) === 0);
  th.fail("ip-a", t1 + 2);
  check("节流:到上限即挡住并给出等待秒数", th.blockedFor("ip-a", t1 + 3) > 0);
  check("节流:别的来源不受牵连", th.blockedFor("ip-b", t1 + 3) === 0);
  check("节流:窗口过后自动放行", th.blockedFor("ip-a", t1 + 60_001) === 0);
  th.fail("ip-c", t1);
  th.reset("ip-c");
  check("节流:登录成功即清零", th.blockedFor("ip-c", t1 + 1) === 0);
}

check("consult 早失败闸自检", consultSelftest());
{
  const secret = Buffer.from("0123456789abcdef0123456789abcdef", "utf8");
  const command = { id: "cmd-1", kind: "declare", route: "intent" };
  const proposal = { target: "goal", slug: "g", content: "why" };
  const token = signInteraction(secret, command, proposal);
  check("草案签名:原 command+proposal 可确认", verifyInteractionSignature(secret, token, command, proposal));
  check(
    "★ 草案签名:浏览器改 proposal 后确认失败",
    !verifyInteractionSignature(secret, token, command, { ...proposal, slug: "other" }),
  );
}

// 五类 intent 必须翻译成**现有** brain-mcp 工具签名,不能在 panel 发明参数。
{
  const raws = [
    { target: "memory", slug: "one-creator", scope: "project", content: "memo" },
    { target: "project", slug: "new-project", content: "route", area: "venture", goals: ["first-3-users"] },
    { target: "team", slug: "reviewer", scope: "role", content: "does: review" },
    { target: "goal", slug: "new-goal", content: "why", area: "venture", horizon: "2026-Q4", success: ["done"] },
    { target: "area", slug: "new-area", content: "why", standard: "healthy", objects: ["Note"] },
  ];
  const calls = raws.map((raw) => {
    const checked = acceptIntent(raw);
    return checked.ok
      ? intentToolCall(checked.intent, approvalArgs("records://approval:cockpit:intent:fixture", "cockpit:intent"))
      : null;
  });
  check(
    "五类声明映射到既有 MCP 工具",
    calls.map((call) => call?.tool).join("|") === "memory_write|project_upsert|team_upsert|goal_upsert|area_upsert",
  );
  check(
    "memory_write 用真实参数 project,不再传不存在的 slug",
    calls[0]?.args.project === "one-creator" && !Object.hasOwn(calls[0]?.args ?? {}, "slug"),
  );
  check(
    "公开 MCP wrapper 不接 intent_id,panel 不多传",
    calls.every((call) => call != null && !Object.hasOwn(call.args, "intent_id")),
  );
  check(
    "审批绑定前后的意图命令遵循 JSON 省略语义，绝不传 null 可选字段",
    calls.every((call) => call != null && Object.values(call.args).every((value) => value !== null)),
  );
  check(
    "每个显式声明写都携带同一 records approval 上下文",
    calls.every((call) => typeof call?.args.approval_ref === "string"
      && call.args.approval_ref.startsWith("records://approval:cockpit:intent:")
      && call.args.approval_choice === "once"
      && call.args.approval_source === "cockpit:intent"),
  );
}

// ── 配置读取:空串必须视同未设(2026-07-28 线上事故回归)───────────────────────
// `docker-compose.yml` 用 `${VAR:-}` 传参,变量没配时注入的是**空串不是 undefined**;
// 而 `??` 只挡 null/undefined,`Number("")` 是 **0**。线上表现:bot 一开口就回
// 「问题最多 0 字(收到 2)」。同一个根因还会让超时变 0ms、ask 配额变 0、baseUrl/model 变空串。
{
  const K = "OC_SMOKE_ENV_PROBE";
  const saved = process.env[K];

  // ★真负例:这几条在修复前会**实际失败**(envNum 返回 0 / envStr 返回空串)
  for (const blank of ["", "   "]) {
    process.env[K] = blank;
    check(`envNum:空串 ${JSON.stringify(blank)} 回落默认而不是 0`, envNum(K, 500) === 500);
    check(`envStr:空串 ${JSON.stringify(blank)} 回落默认而不是空`, envStr(K, "hy3") === "hy3");
  }

  delete process.env[K];
  check("envNum:未设时回落默认", envNum(K, 500) === 500);
  check("envStr:未设时回落默认", envStr(K, "hy3") === "hy3");

  // 正路不能被默认吞掉 —— 否则"永远用默认"也能让上面几条全绿,等于没测
  process.env[K] = "120";
  check("envNum:真值照常生效", envNum(K, 500) === 120);
  process.env[K] = "glm-5.2";
  check("envStr:真值照常生效", envStr(K, "hy3") === "glm-5.2");

  process.env[K] = "abc";
  check("envNum:非数字回落默认,不放 NaN 出去", envNum(K, 500) === 500);

  if (saved === undefined) delete process.env[K];
  else process.env[K] = saved;
}

// 不变量:入口长度上限一旦为 0,中继就是个只会拒绝的壳子。
// (ADR 0088:baseUrl/model/apiKey/配额/答案上限五项随本地编排器删除 —— panel 不再有 LLM。)
check("config:入口长度上限 > 0", config.input.maxInputChars > 0);

console.log(
  `projection smoke: ${passed} 过 · ${failures.length} 败` + (failures.length ? `\n  败:${failures.join("\n  败:")}` : ""),
);
console.log(
  `  消息 ${snap.messages.length} 条 · 项目 ${snap.projects.reduce((n, g) => n + g.projects.length, 0)} 个 · ` +
    `角色 ${snap.team.roles} · 基建 ${snap.infra.reduce((n, g) => n + g.items.length, 0)} 项 · 意图 ${snap.intents.length}`,
);

// 用 exitCode 而不是 process.exit():上面 `fetch` 打过 stub,undici 的 keep-alive 连接
// 此刻还没散场,硬 exit 会和正在关闭的句柄撞上 —— Windows 上直接 libuv 断言崩溃
// (`Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)`),退出码变成崩溃码,
// 结果就是**测试全绿却报失败**,比测试红了更坏。设 exitCode 让事件循环自己排空。
process.exitCode = failures.length ? 1 : 0;

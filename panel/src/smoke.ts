import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { buildRecords, buildRuns, project } from "./project.js";
import { buildTasks } from "./tasks.js";
import { ask, consultForMode, contextFor, estimateTokens, jumpsFor, parseTriage } from "./ask.js";
import { acceptAskMode, selftest as consultSelftest } from "./consult.js";
import { parseInteractionCandidate, parseRunCandidate } from "./interaction.js";
import { intentToolCall } from "./intent-tool.js";
import { signInteraction, verifyInteractionSignature } from "./interaction-signature.js";
import { runReceiptFromResult, runToolCall } from "./run-tool.js";
import { acceptWorkItemCreate, workItemResult, workItemToolCall } from "./work-items.js";
import {
  PROJECT_CREATION_PROMPT,
  WORK_ITEM_CREATION_PROMPT,
  acceptCreationStepRequest,
  acceptProjectCreate,
  compileCreationStep,
  creationStepNeedsModel,
  nextCreationStep,
  parseCreationPatch,
  sanitizeCreationDraft,
} from "./creation.js";
import {
  acceptRecordSource,
  answerRecord,
  changeRecord,
  intentRecord,
  persistRecord,
  runRecord,
  signRecordRetry,
  verifyRecordRetry,
} from "./records.js";
import { accept as acceptIntent } from "./intents.js";
import { createAskQuota } from "./quota.js";
import {
  authenticatePrincipal,
  issuePrincipalSession,
  parsePartnerLogins,
  principalFromSession,
  scopeCockpit,
} from "./principal.js";
import {
  SESSION_COOKIE,
  clearedCookie,
  cookieFrom,
  createLoginThrottle,
  credentialsOk,
  issueSession,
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
import { extractDynamicContextRefs } from "./context/client.js";
import { proposeUiActions } from "./bot/ui-action.js";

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
check("token 估算:中文与 ASCII 都返回正数", estimateTokens("目标 Goal") > 0);
check("正文引用:只提取闭集稳定 ref 并去重",
  JSON.stringify(extractDynamicContextRefs(
    "读 memory://project/one-creator 和 artifact://task-1/report；再读 memory://project/one-creator，不读 https://evil.test/x",
  )) === JSON.stringify(["memory://project/one-creator", "artifact://task-1/report"]));
{
  const scopedProject: CockpitSnapshot = {
    ...snap,
    projects: [{ key: "os", label: "OS", projects: [{
      slug: "one-creator", title: "One-Creator", category: "os", substrate: "t2",
      running: 0, blocked: 0, ready: 0,
      memory_ref: { label: "项目记忆", href: "memory://one-creator" },
    }] }],
  };
  check("正文引用:项目对象页自然语言推导已裁剪 memory_ref",
    extractDynamicContextRefs("总结这份项目记忆", scopedProject,
      { view: "projects", selection: "project:one-creator" })[0] === "memory://one-creator");
  const taskBase = snap.tasks?.[0];
  const taskWithArtifact = taskBase ? {
    ...taskBase,
    artifacts: [{ label: "Artifact body", href: `artifact://${taskBase.id}/report` }],
  } : null;
  const artifactSnapshot: CockpitSnapshot = taskWithArtifact ? { ...snap, tasks: [taskWithArtifact] } : snap;
  check("正文引用:Task 详情自然语言推导已裁剪 Artifact refs",
    taskWithArtifact == null || extractDynamicContextRefs("展开交付物正文", artifactSnapshot,
      { view: "task", selection: taskWithArtifact.id }).includes(taskWithArtifact.artifacts[0].href));
}
check("UI Action:普通解释不产生页面动作",
  proposeUiActions("项目和目标有什么区别", { kind: "founder", id: "founder" }).length === 0);
{
  const proposal = proposeUiActions("带我去记录页", { kind: "founder", id: "founder" })[0];
  check("UI Action:Founder 导航意图编译成闭集 view",
    proposal?.call.id === "ui.navigate" && proposal.call.params.view === "records");
}
check("UI Action:typed object 只产生 select-object",
  proposeUiActions("打开 project:one-creator", { kind: "founder", id: "founder" })[0]?.call.id === "ui.select-object");
check("UI Action:Partner 不能被导航到私域 Team",
  proposeUiActions("带我去团队页", { kind: "partner", id: "partner", projects: ["one-creator"] }).length === 0);
check("UI Action:Partner 仅可打开项目对象",
  proposeUiActions("打开 goal:first-3-users", { kind: "partner", id: "partner", projects: ["one-creator"] }).length === 0
  && proposeUiActions("打开 project:one-creator", { kind: "partner", id: "partner", projects: ["one-creator"] }).length === 1);

// P6 partner projection: authorization is server-side construction, never frontend hiding.
{
  const scopedSource: CockpitSnapshot = {
    ...snap,
    sources: { projects: { ok: true }, runs: { ok: true }, records: { ok: true }, team: { ok: true } },
    focus: { mainline: "founder secret focus", weekly: ["secret"], notdoing: ["secret"] },
    projects: [{ key: "shared", label: "shared", projects: [
      { slug: "shared-public", title: "Shared", category: "venture", substrate: "t0",
        exposure: "public", board: "shared-board", running: 1, blocked: 0, ready: 0,
        area: "founder-secret-area", goals: ["founder-secret-goal"], division: "internal-secret-division",
        attention: { severity: "high", note: "internal" }, instances: [{ kind: "cron", name: "secret-cron", state: "running" }],
        memory_ref: { label: "memory", href: "memory://shared-public" } },
      { slug: "listed-private", title: "Private", category: "venture", substrate: "t0",
        exposure: "private", board: "private-board", running: 1, blocked: 0, ready: 0 },
      { slug: "other-public", title: "Other", category: "venture", substrate: "t0",
        exposure: "public", board: "other-board", running: 1, blocked: 0, ready: 0 },
    ] }],
    messages: [
      { id: "shared", severity: "high", group: "workflow", summary: "shared message",
        evidence_ref: { label: "card", href: "kanban://shared-board/1" },
        action_ref: { label: "internal", href: "repo://one-creator/private" }, guide: "internal guide",
        origin: { kind: "project", slug: "shared-public", label: "Shared" } },
      { id: "other", severity: "high", group: "workflow", summary: "other secret",
        evidence_ref: { label: "card", href: "kanban://other-board/2" },
        origin: { kind: "project", slug: "other-public", label: "Other" } },
    ],
    runs: [
      { source: { authority: "hermes-kanban", board: "shared-board", card_id: 1, run_id: 11 }, title: "shared run",
        state: "running", holder: "system", native_status: "running", depends_on: [], unlocks: [], last_event: null, evidence: [] },
      { source: { authority: "hermes-kanban", board: "other-board", card_id: 2, run_id: 22 }, title: "other secret",
        state: "running", holder: "system", native_status: "running", depends_on: [], unlocks: [], last_event: null, evidence: [] },
    ],
    tasks: [
      { id: "task_shared", context_id: "ctx-founder-secret", title: "shared task", objective: "shared objective",
        labels: { kind: "security", source: "founder", risk: "high", tags: ["founder-sensitive"] },
        project: { label: "shared-public", href: "project://shared-public" }, goals: [{ label: "secret", href: "goal://secret" }],
        state: "TASK_STATE_WORKING", substate: "waiting-agent", holder: "agent",
        assigned_agent: { state: "known", ref: { label: "dev", href: "agent://dev" } },
        coordinator: { state: "known", ref: { label: "hermes", href: "agent://hermes" } },
        success: ["shared success"], constraints: ["founder-secret-constraint"],
        next_action: { actor: "agent", label: "internal next", guide: "founder-secret-guide",
          surface: { label: "webui", href: "hermes-webui://kanban" } },
        artifacts: [{ label: "private repo", href: "repo://secret/artifact" }],
        attempt: { id: "attempt-founder-secret", executor: { label: "dev", href: "agent://dev" },
          hand: { label: "cc-core", href: "hand://cc-core" }, state: "active",
          started_at: "2026-07-28T00:00:00Z", heartbeat_at: "2026-07-28T00:01:00Z", ended_at: null },
        evidence: [{ label: "shared card", href: "kanban://shared-board/1" }, { label: "private", href: "repo://secret" }],
        updated_at: "2026-07-28T00:00:00Z",
        execution: { kind: "backend", backend: { label: "Hermes", href: "infra://hermes-kanban" },
          nativeEvidence: [{ label: "card", href: "kanban://shared-board/1" }] }, legacy: false },
      { id: "task_other", context_id: null, title: "other secret task",
        project: { label: "other-public", href: "project://other-public" }, goals: null,
        state: "TASK_STATE_SUBMITTED", holder: "agent", assigned_agent: { state: "unknown" },
        coordinator: { state: "unknown" }, success: null, constraints: null, artifacts: null,
        evidence: [], updated_at: null, execution: { kind: "direct" }, legacy: false },
    ],
    records: [
      { receipt_id: "shared-record", type: "run", at: "2026-07-28T00:00:00Z", actor: "dev", outcome: "completed",
        targets: [{ label: "shared", href: "project://shared-public" }],
        evidence: [{ label: "card", href: "kanban://shared-board/1" }, { label: "repo", href: "repo://secret" }],
        memory: { label: "memory", href: "memory://shared-public" } },
      { receipt_id: "other-record", type: "run", at: "2026-07-28T00:00:00Z", actor: "dev", outcome: "completed",
        targets: [{ label: "other", href: "project://other-public" }], evidence: [] },
    ],
  };
  const partner = scopeCockpit(scopedSource, { kind: "partner", id: "alice", projects: ["shared-public", "listed-private"] });
  const serializedPartner = JSON.stringify(partner);
  check("P6:partner 只得到显式授权且 exposure=public 的项目",
    partner.projects.flatMap((group) => group.projects.map((item) => item.slug)).join() === "shared-public");
  check("P6:partner Runs/消息/Records 同 project board 裁剪",
    partner.runs?.map((run) => run.title).join() === "shared run"
    && partner.tasks?.map((task) => task.title).join() === "shared task"
    && partner.messages.map((message) => message.id).join() === "shared"
    && partner.records?.map((record) => record.receipt_id).join() === "shared-record");
  check("P6:partner 不出团队/基建/全局目标/内部慢变量",
    partner.team.roles === 0 && partner.infra.length === 0 && partner.goals.length === 0 && partner.areas.length === 0
    && !serializedPartner.includes("secret-cron") && !serializedPartner.includes("internal guide")
    && !serializedPartner.includes("founder-secret-goal") && !serializedPartner.includes("founder-secret-area")
    && !serializedPartner.includes("internal-secret-division")
    && !serializedPartner.includes("ctx-founder-secret")
    && !serializedPartner.includes("founder-secret-constraint")
    && !serializedPartner.includes("founder-secret-guide")
    && !serializedPartner.includes("founder-sensitive")
    && !serializedPartner.includes("attempt-founder-secret") && !serializedPartner.includes("hand://")
    && !serializedPartner.includes("agent://") && !serializedPartner.includes("infra://")
    && !serializedPartner.includes("memory://") && !serializedPartner.includes("repo://"));
  check("P6:founder 投影保持同一对象", scopeCockpit(scopedSource, { kind: "founder", id: "founder" }) === scopedSource);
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
const withoutTasks = { ...raw };
delete withoutTasks.tasks;
check("Tasks 缺席 = 未知(null),不是确认空", buildTasks(withoutTasks) === null);
check("Tasks 已知空 = []", buildTasks({ ...raw, tasks: [] })?.length === 0);
if (raw.tasks?.length) {
  const tasks = buildTasks(raw);
  check("Task ID opaque 透传且 A2A state/substate 分离",
    tasks?.[0].id === raw.tasks[0].id
    && tasks[0].state === raw.tasks[0].status.state
    && tasks[0].substate === raw.tasks[0].status.metadata?.["https://oc.enjoyapier.cloud/extensions/task/v1"]?.substate);
  check("WorkItem labels 从 A2A Task metadata 原样投影",
    tasks?.[0].labels?.kind === raw.tasks[0].metadata["https://oc.enjoyapier.cloud/extensions/task/v1"]?.labels?.kind);
  check("Brain Task 与 legacy Task 同时可投影且不解析 ID",
    tasks != null
    && tasks.some((task) => task.legacy === false)
    && tasks.some((task) => task.legacy === true));
}

// Founder WorkItem creation is a typed Brain Task write, never a hidden Hermes Card write.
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
    request_id: "wi-12345678-1234-4234-9234-123456789abc",
    title: "Create WorkItem entry",
    objective: "Prove Cockpit creates one coarse Brain-owned WorkItem.",
    project_ref: "project://one-creator",
    goal_refs: [],
    assigned_agent_ref: "agent://dev",
    success_criteria: ["Task appears in the authoritative projection"],
    constraints: ["Do not create a Hermes Card"],
    labels: {
      kind: "feature", intent: "build", source: "founder", impact: "high",
      urgency: "soon", risk: "low", horizon: "this-cycle", tags: ["cockpit"],
    },
  };
  const accepted = acceptWorkItemCreate(creationSnapshot, draft);
  check("WorkItem:受控 founder 草案通过", accepted.ok);
  if (accepted.ok) {
    const call = workItemToolCall(accepted.value);
    const args = call.args as { request_extension: Record<string, unknown>; task_extension: Record<string, unknown> };
    const execution = args.task_extension.execution as Record<string, unknown>;
    check("WorkItem:唯一写路径是 direct delegated task_send",
      call.tool === "task_send"
      && args.request_extension.executionMode === "delegated"
      && execution.mode === "delegated"
      && execution.backendRef === null
      && Array.isArray(execution.nativeRefs) && execution.nativeRefs.length === 0);
  }
  check("WorkItem:epic 不会混入 kind",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, labels: { ...draft.labels, kind: "epic" } }).ok);
  check("WorkItem:未知项目 fail-closed",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, project_ref: "project://unknown" }).ok);
  check("WorkItem:未知 Agent fail-closed",
    !acceptWorkItemCreate(creationSnapshot, { ...draft, assigned_agent_ref: "agent://unknown" }).ok);
  const result = workItemResult({ ok: true, task: { id: "opaque-task-id", status: { state: "TASK_STATE_SUBMITTED" } } });
  check("WorkItem:只向 Web 返回 opaque id 与状态", result.ok && result.value.id === "opaque-task-id");

  const initial = nextCreationStep(creationSnapshot, "work-item", {});
  check("创建助手:WorkItem 从最小标题问题开始",
    initial.ok && initial.value.type === "creation_question" && initial.value.question.field === "title");
  check("创建助手:WorkItem 专用 prompt 明示不是 HermesCard",
    WORK_ITEM_CREATION_PROMPT.includes("不是 HermesCard") && WORK_ITEM_CREATION_PROMPT.includes("backendRef"));
  check("创建助手:模型不能注入执行字段",
    !parseCreationPatch('{"patch":{"backendRef":"infra://hermes-kanban"}}', "work-item").ok);
  check("创建助手:公网请求多余字段显式拒绝",
    !acceptCreationStepRequest({ kind: "work-item", message: "create", backendRef: "infra://hermes-kanban" }).ok);
  check("创建助手:未知项目不会进入结构化状态",
    !sanitizeCreationDraft(creationSnapshot, "work-item", { project_ref: "project://unknown" }).ok);

  const selectedProject = await compileCreationStep(creationSnapshot, {
    kind: "work-item",
    draft: { title: draft.title, objective: draft.objective },
    field: "project_ref",
    answer: "project://one-creator",
  });
  check("创建助手:受控选项轮不调用 LLM 也能推进",
    selectedProject.ok
    && selectedProject.value.type === "creation_question"
    && "project_ref" in selectedProject.value.draft
    && selectedProject.value.draft.project_ref === "project://one-creator");
  check("创建助手:只有自由文本轮消耗 LLM",
    !creationStepNeedsModel({ kind: "work-item", field: "project_ref", answer: "project://one-creator" })
    && creationStepNeedsModel({ kind: "work-item", field: "title", answer: "A title" }));

  const projectDraft = {
    slug: "new-project",
    title: "New Project",
    content: "Own one bounded outcome and route matching work here.",
    area: "amplifier",
    category: "lab",
    goals: [],
  };
  const projectStep = nextCreationStep(creationSnapshot, "project", projectDraft);
  check("创建助手:Project 完整草案可到确认态",
    projectStep.ok && projectStep.value.type === "creation_ready");
  const acceptedProject = acceptProjectCreate(creationSnapshot, projectDraft);
  check("创建助手:Project create wrapper 产出既有 project intent",
    acceptedProject.ok && acceptedProject.value.target === "project" && acceptedProject.value.slug === "new-project");
  check("创建助手:Project 新建入口拒绝覆盖已有 slug",
    !acceptProjectCreate(creationSnapshot, { ...projectDraft, slug: "one-creator" }).ok);
  check("创建助手:Project prompt 复用 project_upsert 且禁 exposure",
    PROJECT_CREATION_PROMPT.includes("project_upsert") && PROJECT_CREATION_PROMPT.includes("exposure"));
  check("创建助手:模型不能注入 Project 控制器",
    !parseCreationPatch('{"patch":{"exposure":"public"}}', "project").ok);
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
  const taskRecords = buildRecords(raw)?.filter((record) => record.type === "task") ?? [];
  check("P8:Task receipt 透传 task/project target 与 Artifact ref",
    taskRecords.length === 1
    && taskRecords[0].targets.some((ref) => ref.href.startsWith("task://"))
    && taskRecords[0].evidence.some((ref) => ref.href.startsWith("repo://")));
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
{
  const dirty = JSON.parse(JSON.stringify(raw)) as BrainSnapshot;
  dirty.sources = {
    ...dirty.sources,
    memory: { ok: false, error: "FileNotFoundError: 记忆根不存在:/home/kexingshi/workspace/one-creator/hermes-home/memories" },
  } as BrainSnapshot["sources"];
  const cleaned = JSON.stringify(project(dirty, []));
  check("兜底消毒:抹掉宿主用户名与路径前缀", !cleaned.includes("/home/kexingshi"));
  check("兜底消毒:保留末两段(别把信号也消毒掉)", cleaned.includes("hermes-home/memories"));
}

// ───────────────────────── bot 层 ─────────────────────────
// 上下文编译:送进 LLM 的那段文本是**这台公网机唯一主动外发的内容**,
// 它的安全边界必须自己被测,不能只靠"快照本来就干净"这个上游假设。
const ctx = contextFor(snap);
check("bot 上下文不含私域绝对路径", !/\/home\/[a-z-]+\/|C:\\\\Users\\\\/.test(ctx));
check("bot 上下文不含疑似凭据", !/(api[_-]?key|bearer\s+\S{8,}|sk-[a-z0-9-]{16,})/i.test(ctx));
check("bot 上下文覆盖工作项与四频道", ["# 焦点", "# 现在需要你", "# 工作项(A2A Task)", "# 项目", "# 团队", "# 基础设施"].every((h) => ctx.includes(h)));

// 跳转不许凭空发明:模型说了个快照里没有的 URL,就不能变成可点的按钮。
check("跳转不采纳发明的 URL", jumpsFor(snap, "详见 https://evil.example.com/pwn 与 /bogus-path").length === 0);
const realRef = snap.messages[0]?.evidence_ref;
if (realRef) {
  check("跳转能认出快照里真实存在的引用", jumpsFor(snap, `请看 ${realRef.href}`).some((r) => r.href === realRef.href));
}
check("跳转数量有上限(不淹带宽)", jumpsFor(snap, snap.messages.map((m) => m.evidence_ref.href).join(" ")).length <= 6);

// Records 写链:业务回执只编成 metadata,索引失败不能反写业务成功,只能给可验证的重试凭证。
{
  const secret = Buffer.alloc(32, 7);
  const answer = answerRecord(
    "ask-001",
    { answer: "结论", jumps: [{ label: "旧 action", href: "不是语义引用" }], sources_used: ["projects"], consulted: { profile: "project-learner", task: "review" } },
    snap.generated_at,
    { view: "projects", selection: "one-creator" },
    "2026-07-28T10:00:00+08:00",
  );
  check("Records:咨询回答只存 profile 证据与上下文引用",
    answer.target_refs[0] === "cockpit://projects/one-creator"
    && answer.evidence_refs[0] === "profile://project-learner/review"
    && answer.evidence_refs.length === 1
    && !("body" in answer));

  const managed = answerRecord(
    "manage-001",
    { answer: "已修改", jumps: [], sources_used: ["infra"], consulted: { profile: "infra-manager", task: "manage" } },
    snap.generated_at,
    { view: "infra", selection: "infra:core-host" },
    "2026-07-29T00:00:00Z",
  );
  check("Records:直接管理记为 change/applied 而非只读 answer",
    managed.type === "change"
    && managed.outcome === "applied"
    && managed.actor === "infra-manager"
    && managed.evidence_refs[0] === "profile://infra-manager/manage");

  const command = {
    id: "cmd-20260728-abcdefgh", utterance: "更新目标", kind: "declare" as const,
    context: [], route: "intent" as const, requires_confirmation: true,
  };
  const change = changeRecord({
    type: "change_receipt", command, intent_id: "it-1", target: "goal", slug: "north-star",
    state: "applied", applied_at: "2026-07-28T10:01:00+08:00",
    proposal: { target: "goal", content: "why" }, result: { private: "must-not-copy" },
    evidence: [{ label: "goal", href: "repo://one-creator/goal/core/goals.yaml" }],
  });
  check("Records:变更回执不复制 result", change.target_refs[0] === "goal://north-star" && !("result" in change));

  const runCommand = { ...command, kind: "delegate" as const, route: "run" as const };
  const run = runRecord({
    type: "run_receipt", command: runCommand, state: "staged", project: "one-creator", card_ids: [7],
    plan: { mode: "single-card", project: "one-creator", title: "t", assignee: "dev", body: "b", success: ["s"], constraints: [] },
    staged_at: "2026-07-28T10:02:00+08:00", result: { private: "must-not-copy" },
    evidence: [{ label: "card", href: "kanban://one-creator/7" }],
  });
  check("Records:Run 回执只指向 project/card", run.target_refs[0] === "project://one-creator" && run.evidence_refs[0] === "kanban://one-creator/7");

  const recorded = await persistRecord(change, secret, async () => ({ ok: true, ref: "records://cmd-20260728-abcdefgh" }));
  check("Records:私域确认稳定 ref 才算 recorded", recorded.state === "recorded");
  const pending = await persistRecord(change, secret, async () => { throw new Error("brain unavailable"); });
  check("Records:索引失败返回同 ID 可重试,不改业务结果",
    pending.state === "pending" && pending.receipt_id === change.receipt_id && pending.detail === "brain unavailable");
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

// 配额闸:用假时钟测,不靠 sleep —— 靠等的测试最后都会被人删掉。
{
  const q = createAskQuota({ perIdentityPerMinute: 2, globalPerDay: 3 });
  const t0 = 1_000_000;
  check("配额:额度内放行", q.take("a", t0).ok && q.take("a", t0 + 1).ok);

  const third = q.take("a", t0 + 2);
  check("配额:超每分钟即拒", !third.ok && third.ok === false && third.scope === "identity");
  check("配额:拒时给出 retry_after", third.ok === false && third.retryAfterSec > 0 && third.retryAfterSec <= 60);

  // 关键:被拒的请求**不许**消耗全局日额度,否则限流器自己成了额度放大器。
  check("配额:被拒不吃全局额度", q.take("b", t0 + 3).ok);

  const exhausted = q.take("c", t0 + 4);
  check("配额:全局日闸兜底", !exhausted.ok && exhausted.ok === false && exhausted.scope === "global");
  check("配额:换身份也绕不过全局闸", q.take("d", t0 + 5).ok === false);
  check("配额:跨分钟窗口恢复", q.take("a", t0 + 61_000).ok === false); // 全局仍满 → 仍拒,证明两道闸独立
  check("配额:跨日窗口恢复", q.take("a", t0 + 86_400_001).ok === true);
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

// ask 全链路:本地 stub 顶替 LLM,验请求形状 + 空答案分支,不需要任何真实凭据。
{
  const seen: { auth?: string; body?: Record<string, unknown> } = {};
  let reply = "先看 critical 那条,证据在快照里。";
  let providerUsage: { prompt_tokens: number; completion_tokens: number; total_tokens: number } | undefined = {
    prompt_tokens: 321, completion_tokens: 23, total_tokens: 344,
  };

  const stub = createServer((req, res) => {
    let raw = "";
    req.on("data", (c) => (raw += c));
    req.on("end", () => {
      seen.auth = req.headers.authorization;
      seen.body = JSON.parse(raw) as Record<string, unknown>;
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify({ choices: [{ message: { content: reply } }], ...(providerUsage ? { usage: providerUsage } : {}) }));
    });
  });

  await new Promise<void>((r) => stub.listen(0, "127.0.0.1", r));
  const port = (stub.address() as AddressInfo).port;

  const saved = { baseUrl: config.llm.baseUrl, apiKey: config.llm.apiKey };
  config.llm.baseUrl = `http://127.0.0.1:${port}/v1`;
  config.llm.apiKey = "stub-key-not-a-real-credential";

  try {
    const semantic = toSemanticBundle(searchSemanticCatalog(founderSemantic, "现在最该处理什么?", { view: "home" }));
    const dynamic = {
      refs: [{ ref: "memory://project/one-creator", content_type: "text/markdown" }],
      prompt: "# 动态正文上下文\n<<<DYNAMIC_CONTEXT\nprivate body only in current prompt\nDYNAMIC_CONTEXT\n<<<END_DYNAMIC_CONTEXT>>>",
    };
    const out = await ask(snap, "现在最该处理什么?", undefined, { view: "home" }, "snapshot", semantic, dynamic);
    check("ask:返回非空答案", out.answer === reply);
    check("ask:带上 Bearer 凭据", seen.auth === "Bearer stub-key-not-a-real-credential");
    check("ask:设了 max_tokens(成本闸)", seen.body?.max_tokens === config.llm.maxAnswerTokens);
    check("ask:不开流式(契约是一次性 JSON)", seen.body?.stream === false);
    check("ask:sources_used 只列活着的源", out.sources_used.every((k) => snap.sources[k]?.ok));
    check("ask:返回语义来源与目录 revision",
      (out.semantic_refs?.length ?? 0) > 0 && out.catalog_revision === founderSemantic.revision);
    const sent = JSON.stringify(seen.body?.messages ?? []);
    check("ask:本地语义卡进入 prompt", sent.includes("系统语义说明书") && sent.includes("surface.cockpit.home"));
    check("ask:授权动态正文只进入当前 prompt", sent.includes("private body only in current prompt"));
    check("ask:浏览器只收正文 provenance,不收 body",
      out.dynamic_context?.[0]?.ref === "memory://project/one-creator"
      && !JSON.stringify(out.dynamic_context).includes("private body only"));
    check("ask:Record 保持 metadata-only",
      !JSON.stringify(answerRecord("ask-dynamic", out, snap.generated_at)).includes("private body only"));
    check("ask:优先使用 provider token usage",
      out.llm_usage?.source === "provider" && out.llm_usage.total_tokens === 344 && out.llm_usage.calls === 1);

    providerUsage = undefined;
    reply = "估算 usage 的回答";
    const estimated = await ask(snap, "估算这次 token", undefined, undefined, "snapshot", semantic);
    check("ask:provider 不回 usage 时明确标 estimated",
      estimated.llm_usage?.source === "estimated" && (estimated.llm_usage.total_tokens ?? 0) > 0);

    reply = "   ";
    let threw = false;
    try {
      await ask(snap, "再问一次");
    } catch {
      threw = true;
    }
    check("ask:空答案要报错而非静默返回空", threw);

    config.llm.apiKey = "";
    let noKeyThrew = false;
    try {
      await ask(snap, "没配 key 呢");
    } catch {
      noKeyThrew = true;
    }
    check("ask:未配 key 时明确失败(前端才好走兜底)", noKeyThrew);
  } finally {
    config.llm.baseUrl = saved.baseUrl;
    config.llm.apiKey = saved.apiKey;
    // 必须等它真的关掉再往下走:句柄还在关闭中就 process.exit,libuv 会直接断言崩溃
    // (实测 Windows 上 `Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)`)。
    await new Promise<void>((r) => stub.close(() => r()));
  }
}

// ── 分诊(ADR 0075)—— ★ 这里每一条都是**安全性质**,不是功能。
//    分诊器的输出是 LLM 产的 = **不可信输入**。它可能是散文、可能带围栏、
//    可能编一个不存在的 profile。任何一步失败都必须**降级为直答**而不是报错 ——
//    分诊选错的最坏后果是“答得浅”,让用户看到 500 比答得浅更糟。
check("分诊:direct 路线返回 null", parseTriage('{"route":"direct"}') === null);
check("分诊:散文降级为直答", parseTriage("我觉得应该问问 project-learner") === null);
check("分诊:半个 JSON 降级为直答", parseTriage('{"route":"consult"') === null);
check("分诊:空串降级为直答", parseTriage("") === null);
check(
  "分诊:容忍 ```json 围栏(模型最常见的多嘴)",
  parseTriage('```json\n{"route":"consult","profile":"project-learner","task":"review"}\n```')
    ?.profile === "project-learner",
);
check(
  "★ 分诊:LLM 编的 profile 过不了闸 → 降级为直答(不给它开后门)",
  parseTriage('{"route":"consult","profile":"cto","task":"review"}') === null,
);
check(
  "★ 分诊:LLM 不能把普通问答升级成 infra-manager 写操作",
  parseTriage('{"route":"consult","profile":"infra-manager","task":"manage"}') === null,
);
check(
  "★ 分诊:LLM 编的 scope 路径穿越 → 降级为直答",
  parseTriage('{"route":"consult","profile":"project-learner","task":"review","scope":{"project":"../../etc/passwd"}}') === null,
);
check(
  "分诊:合法 consult 真的通过",
  parseTriage('{"route":"consult","profile":"team-consult","task":"explain","scope":{"goal":"venture"}}')
    ?.task === "explain",
);

check("consult 早失败闸自检", consultSelftest());
check("咨询模式:缺省为 auto", acceptAskMode(undefined) === "auto");
check("咨询模式:任意 profile 字符串进不来", acceptAskMode("cto") === null);
{
  const explicit = consultForMode("project-review", "检查这个项目", { view: "projects", selection: "project:one-creator" });
  check(
    "显式项目复盘:typed 对象解包成真实 project slug",
    explicit?.profile === "project-learner"
      && explicit.task === "review"
      && explicit.scope?.project === "one-creator"
      && explicit.verbatim === "检查这个项目",
  );
  const team = consultForMode("team-consult", "谁适合做", { view: "team" });
  check("显式团队咨询:固定零写 profile", team?.profile === "team-consult" && team.task === "explain");
  const infra = consultForMode(
    "infra-manage", "把这台机器标为离线", { view: "infra", selection: "infra:core-host" });
  check(
    "显式基建管理:固定写 profile + typed Infra scope",
    infra?.profile === "infra-manager"
      && infra.task === "manage"
      && infra.scope?.infra === "core-host"
      && infra.verbatim === "把这台机器标为离线",
  );
}

// ── P3 交互编译:LLM JSON 是不可信输入,必须重新走 intent 白名单。──────────────
{
  const goal = snap.goals[0];
  const good = parseInteractionCandidate(
    JSON.stringify({
      type: "change",
      target: "goal",
      slug: goal?.slug ?? "first-3-users",
      content: "验证本季目标",
      area: goal?.area ?? "venture",
      horizon: "2026-Q4",
      success: ["拿到真实证据"],
    }),
    snap,
    "更新这个目标",
    { view: "goals", selection: `goal:${goal?.slug ?? "first-3-users"}` },
  );
  check("交互编译:合法 goal 生成待确认草案", good.type === "change_draft" && good.command.requires_confirmation);
  check(
    "交互编译:typed 对象生成显式 goal ContextRef",
    good.type === "change_draft"
      && good.command.context.some((ref) => ref.kind === "goal" && ref.id === (goal?.slug ?? "first-3-users")),
  );
  check(
    "交互编译:既有目标只做 read-model 可知的 diff",
    good.type === "change_draft" && ["update", "create"].includes(good.preview.mode),
  );

  const readonly = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "area", slug: "venture", content: "不该执行", budget: 99 }),
    snap,
    "把创业配额改成 99",
  );
  check(
    "★ 交互编译:budget 明确拒绝,不静默忽略",
    readonly.type === "rejected" && readonly.fields?.includes("budget") === true,
  );

  const missing = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "memory", content: "记住这条" }),
    snap,
    "记住这条",
  );
  check("交互编译:缺 slug 只追问,不猜项目", missing.type === "clarify" && missing.missing.includes("slug"));

  const extra = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "memory", slug: "one-creator", content: "x", execute: true }),
    snap,
    "记住并执行",
  );
  check("★ 交互编译:未知字段拒绝,不给 LLM 扩协议", extra.type === "rejected");

  const wrongType = parseInteractionCandidate(
    JSON.stringify({ type: "answer", target: "memory", slug: "one-creator", content: "x" }),
    snap,
    "记住",
  );
  check("★ 交互编译:只有 change/clarify 能进声明路径", wrongType.type === "rejected");

  const badSuccess = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "goal", slug: "new-goal", content: "why", area: "venture", horizon: "2026-Q4", success: "完成" }),
    snap,
    "建目标",
  );
  check("★ 交互编译:success 非数组明确拒绝,不静默丢字段", badSuccess.type === "rejected");

  const thinGoal = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "goal", slug: "new-goal", content: "why", area: "venture" }),
    snap,
    "建目标",
  );
  check(
    "新目标缺 horizon/success 必须追问,不借私域 TODO 占位",
    thinGoal.type === "clarify" && thinGoal.missing.includes("horizon") && thinGoal.missing.includes("success"),
  );

  const thinArea = parseInteractionCandidate(
    JSON.stringify({ type: "change", target: "area", slug: "new-area", content: "why" }),
    snap,
    "建领域",
  );
  check(
    "新领域缺 standard/objects 必须追问,不借私域占位",
    thinArea.type === "clarify" && thinArea.missing.includes("standard") && thinArea.missing.includes("objects"),
  );

  const badAreaRef = parseInteractionCandidate(
    JSON.stringify({
      type: "change",
      target: "goal",
      slug: "new-goal",
      content: "why",
      area: "not-an-active-area",
      horizon: "2026-Q4",
      success: ["done"],
    }),
    {
      ...snap,
      areas: [{
        slug: "venture",
        title: "创业变现",
        why: "验证真实价值",
        standard: "每季有外部验证",
        budget: 50,
        actual_share: null,
        mismatch: null,
        level: null,
        status: "active",
        objects: ["Opportunity"],
        objects_backed: true,
        goals: [],
        projects: [],
      }],
    },
    "建目标",
  );
  check("交互编译:无效 area 在公网早失败,私域仍保留二次校验", badAreaRef.type === "rejected");
}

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

// ── P4C 单卡派发:本地 LLM 只编译一个可独立验收交付物,复杂活路由 /work plan。────
{
  const runSnap: CockpitSnapshot = {
    ...snap,
    projects: [{ key: "amplifier", label: "放大器", projects: [{
      slug: "one-creator", title: "One-Creator", category: "os", substrate: "t2",
      running: 0, blocked: 0, ready: 0,
    }] }],
    team: {
      ...snap.team,
      portal: {
        stats: { roles: 2, resources: 0, by_kind: [], marketplaces: 0 },
        roster: [
          { name: "dev", division: "engineering", hand: "claude-code", is_orchestrator: false,
            does: "实现", resources: [], resource_count: 0 },
          { name: "cto", division: "leadership", hand: "hermes", is_orchestrator: true,
            does: "编排", resources: [], resource_count: 0 },
        ],
        resources: [], health: [],
      },
    },
  };
  const good = parseRunCandidate(JSON.stringify({
    type: "run", mode: "single-card", project: "one-creator", title: "补 Runs 测试",
    assignee: "dev", body: "实现并验证", success: ["测试通过"], constraints: ["不改状态机"],
  }), runSnap, "让 dev 补 Runs 测试", { view: "projects", selection: "one-creator" });
  check("单卡派发:已知项目/角色/验收 → 待确认 run_draft",
    good.type === "run_draft" && good.command.route === "run" && good.command.requires_confirmation);

  const missing = parseRunCandidate(JSON.stringify({
    type: "run", mode: "single-card", project: "one-creator", title: "补测试",
    assignee: "dev", body: "实现", constraints: [],
  }), runSnap, "补测试");
  check("单卡派发:缺 success 只追问,不造空验收", missing.type === "clarify" && missing.missing.includes("success"));

  const multi = parseRunCandidate(JSON.stringify({
    type: "run", mode: "single-card", project: "one-creator", title: "多步活", assignee: "dev",
    body: "做完", success: ["完成"], constraints: [], steps: ["a", "b"],
  }), runSnap, "做多步活");
  check("★ 单卡派发:steps/depends_on 不能绕过成轻量编排", multi.type === "rejected");

  const unknownRole = parseRunCandidate(JSON.stringify({
    type: "run", mode: "single-card", project: "one-creator", title: "活", assignee: "invented-role",
    body: "做", success: ["完成"], constraints: [],
  }), runSnap, "派给不存在角色");
  check("单卡派发:未知角色早失败", unknownRole.type === "rejected");

  const routed = parseRunCandidate(JSON.stringify({
    type: "route", destination: "work-plan", guide: "需要多个角色与依赖边",
  }), runSnap, "完成跨前后端重构");
  check("复杂任务只路由 /work plan,不直接落卡",
    routed.type === "route" && routed.destination.href.startsWith("brain-mcp://work-plan"));

  if (good.type === "run_draft") {
    const call = runToolCall(good.plan);
    const subtask = (call.args.subtasks as Record<string, unknown>[])[0];
    check("单卡草案精确映射 team_commit(只有一张卡)",
      call.tool === "team_commit"
      && call.args.project === "one-creator"
      && (call.args.subtasks as unknown[]).length === 1
      && subtask.assignee === "dev");
    const receipt = runReceiptFromResult(good.command, good.plan,
      { staged: [{ id: 733, title: "补 Runs 测试" }] }, "2026-07-28T02:00:00Z");
    check("team_commit 真实 staged id → RunReceipt + kanban 引用",
      receipt.ok && receipt.receipt.card_ids[0] === 733
      && receipt.receipt.evidence[0].href === "kanban://one-creator/733");
    check("★ team_commit 没 staged card 不得显示成功",
      !runReceiptFromResult(good.command, good.plan, { staged: [] }).ok);
  }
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
    return checked.ok ? intentToolCall(checked.intent) : null;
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

// 不变量:这几个值一旦为 0 / 空,bot 就是个只会拒绝的壳子
check("config:问题上限 > 0", config.llm.maxQuestionChars > 0);
check("config:答案上限 > 0", config.llm.maxAnswerTokens > 0);
check("config:ask 配额 > 0",
  config.llm.quota.perIdentityPerMinute > 0 && config.llm.quota.globalPerDay > 0);
check("config:LLM baseUrl/model 非空", config.llm.baseUrl !== "" && config.llm.model !== "");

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

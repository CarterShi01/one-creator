/**
 * The action plane contract.
 *
 * Never use bare `Action` naming: `action` is already claimed three ways
 * elsewhere in this contract set (UI effects, message-attached buttons, and
 * semantic-catalog system-action cards). The display name is "Action"; the
 * identifier is always `act`/`ActionFlow`.
 *
 * A three-layer model:
 *
 * ```text
 * L2  Session      a long-lived container, may attach to an object, has history
 * L1  ActionFlow   a guided flow: prompt + skill + orchestration
 * L0  Tool         an atomic capability; permission lives only here
 * ```
 *
 * Each layer only orchestrates the next. Three consequences: capturing a
 * thought is not its own kind of write, it is the thinnest wrapper around one
 * L0 tool, with note_kind as that tool's parameter, not a property of the
 * action; one session may run several ActionFlows, since an action is not a
 * session's type but one invocation within it; and permission auditing happens
 * only at L0 — the action catalog can grow to fifty entries without widening
 * the attack surface at all, since every action can only pick from existing L0
 * tools.
 *
 * Three hard rules:
 *
 * 1. Exit contract: an action with no landing point must not exist. This is a
 *    checkable build-time assertion — either `commits` is non-empty or
 *    `advisory: true` is set, or `assertActionFlows()` fails the build. This
 *    guards against a conversation that ends with nothing having happened in
 *    the system.
 * 2. The canvas is an unpersisted proposal, not an editor. Once committed,
 *    ownership of the body transfers to the private side; the cockpit no
 *    longer holds it.
 * 3. More entry points does not mean more write permission. An action is a new
 *    entry point, not a new permission, so `tools` may only reference existing
 *    L0 tool ids.
 */

import type { NavKey } from "./surface.js";
import type { SemanticAudience, SemanticDomain } from "./semantic.js";

/**
 * Which runtime one action runs on, declared explicitly rather than guessed by
 * a model — getting local-vs-background wrong breaks the experience either
 * way: not offloading means a shallow answer, offloading unnecessarily means a
 * long silent wait.
 *
 * `panel` answers within this screen, in seconds; anything not needing to be
 * remembered belongs here. `hermes` needs multiple turns, memory, and skills,
 * taking seconds to minutes, relayed through the Runner boundary.
 *
 * This axis is planned to be renamed once the semantics shift from "which
 * machine runs the LLM" to "does it need a model at all", but that lands
 * together with the orchestrator's retirement, not before — renaming early
 * would tell a false story in the other direction while the panel
 * orchestrator is still running, and this enum is reused by session.ts, whose
 * private-side counterpart silently falls back to `panel` for anything
 * unrecognized. Changing one side alone would silently mis-store every
 * session. The rename must land on both sides together, with existing rows
 * migrated.
 */
export const ACTION_RUNTIMES = ["panel", "hermes"] as const;
export type ActionRuntime = (typeof ACTION_RUNTIMES)[number];

export interface ActionFlowDescriptor {
  schema_version: 1;
  /** A stable id, e.g. `notebook.capture` / `project.create` / `idea.appraise`. */
  id: string;
  label: string;
  /** Reuses the existing nine domains; no new category is invented. */
  domain: SemanticDomain;
  /** Which views pin it to the top, reusing the existing per-view narrowing
  mechanism from manifest compilation. */
  affinity: NavKey[];
  /** One line: when to use it. Also the LLM's basis for choosing it, so it must
  read like natural language. */
  when: string;
  runtime: ActionRuntime;
  /**
   * This action's guiding prompt. Required (checked at build time) when
   * `runtime: "hermes"`.
   *
   * This field was missing until the orchestrator's prompt compilation had to
   * be replaced: previously the prompt was synthesized implicitly by the panel
   * orchestrator. Once that retires, compiling a flow into a prompt has
   * nowhere to happen unless it is made explicit here.
   *
   * Part of the build-time closed set — runtime registration of an action
   * would be an arbitrary prompt-injection surface, so this field must never
   * gain a runtime write path.
   */
  prompt?: string;
  /**
   * The skill activated when handed to the background, reusing an existing one
   * rather than a new concept. `prompt` says what to do this time, `skill`
   * says by what methodology.
   */
  skill?: string;
  /** Which L0 tools it orchestrates (both read and write). Must be an existing
  id from `BOT_TOOLS`. */
  tools: readonly string[];
  /** The subset of `tools` with `effect: "write"`, the action's exit. */
  commits: readonly string[];
  /** Required explicitly when `commits` is empty (a pure guidance/explanation
  action), or the build fails. */
  advisory?: true;
  /** Who can see it; a partner gets only the partner subset. */
  audiences: readonly SemanticAudience[];
  /**
   * Zero-friction direct submission: skips clarify → draft → confirm, input
   * commits immediately. Reserved for actions like capturing a thought that
   * need no guidance — friction decides whether capture gets used at all.
   */
  direct_commit?: true;
}

/**
 * Build-time invariants, each matching one hard rule; missing one becomes,
 * at runtime, "looks usable but nothing happens". Placed in the contract
 * layer rather than the panel, since both web and panel read this table and
 * whichever loads first catches a violation.
 */
export function assertActionFlows(
  flows: readonly ActionFlowDescriptor[],
  knownToolIds: ReadonlySet<string>,
  writeToolIds: ReadonlySet<string>,
): void {
  const seen = new Set<string>();
  for (const flow of flows) {
    if (seen.has(flow.id)) throw new Error(`ActionFlow id 重复:${flow.id}`);
    seen.add(flow.id);

    // rule 1: the exit contract
    if (flow.commits.length === 0 && flow.advisory !== true) {
      throw new Error(
        `ActionFlow ${flow.id} 既没有 commits 也没声明 advisory —— ` +
          "没有落点的行动不许存在(action-plane §3.1①)",
      );
    }
    if (flow.commits.length > 0 && flow.advisory === true) {
      throw new Error(`ActionFlow ${flow.id} 同时有 commits 与 advisory,语义矛盾`);
    }

    // rule 3: no new write permission — the exit must be an existing L0 write
    // tool, an action cannot invent a write path
    for (const tool of flow.tools) {
      if (!knownToolIds.has(tool)) {
        throw new Error(`ActionFlow ${flow.id} 引用了不存在的 L0 工具:${tool}`);
      }
    }
    for (const tool of flow.commits) {
      if (!flow.tools.includes(tool)) {
        throw new Error(`ActionFlow ${flow.id} 的 commits 必须是 tools 的子集:${tool}`);
      }
      if (!writeToolIds.has(tool)) {
        throw new Error(
          `ActionFlow ${flow.id} 把只读工具 ${tool} 当出口 —— ` +
            "出口只能是 effect:\"write\" 的 L0 工具(action-plane §3.1③)",
        );
      }
    }

    // direct submission only holds for a single exit: multiple exits mean a
    // choice, a choice is guidance, and guidance is not zero-friction
    if (flow.direct_commit && flow.commits.length !== 1) {
      throw new Error(`ActionFlow ${flow.id} 声明了 direct_commit,但出口不唯一`);
    }

    // rule 4: an action handed to the background must carry its own prompt. Once
    //    the panel orchestrator retires, nothing synthesizes it anymore — missing
    //    one would not error, it would send an empty instruction to the
    //    background in production, exactly the "looks like it's still running"
    //    failure this repo fears most. This gate is raised now, before
    //    retirement, so retiring the orchestrator becomes a pure deletion.
    if (flow.runtime === "hermes" && !flow.prompt?.trim()) {
      throw new Error(
        `ActionFlow ${flow.id} 是 runtime:"hermes" 却没有 prompt —— ` +
          "编排器退役后没有别处能合成它(ADR 0088 §4)",
      );
    }
    // the reverse: a zero-model action should carry no prompt; one present means
    // runtime is mislabelled
    if (flow.runtime === "panel" && flow.prompt) {
      throw new Error(
        `ActionFlow ${flow.id} 是 runtime:"panel" 却带了 prompt —— ` +
          "零模型的行动没有 prompt 的落点,多半是 runtime 标错了",
      );
    }
  }
}

/** Sorted by principal and the current view: affinity view pinned first, the
 rest sorted stably by id. */
export function rankActionFlows(
  flows: readonly ActionFlowDescriptor[],
  audience: SemanticAudience,
  view: NavKey | null,
): ActionFlowDescriptor[] {
  return flows
    .filter((flow) => flow.audiences.includes(audience))
    .map((flow) => ({
      flow,
      score: view && flow.affinity.includes(view) ? 1 : 0,
    }))
    .sort((l, r) => r.score - l.score || l.flow.id.localeCompare(r.flow.id))
    .map((item) => item.flow);
}

/** The public shape of one action run. The state machine reuses `BotRunView`;
 this only records which run belongs to which action. */
export interface ActionFlowRunRef {
  flow_id: string;
  run_id: string;
  runtime: ActionRuntime;
}

/**
 * The action catalog: a build-time static closed set.
 *
 * Placed in the contract layer rather than the panel for two reasons: both web
 * and panel read it — the panel filters and serves it by principal, web reads
 * it directly offline, and two copies would inevitably drift in the hardest
 * way to notice, a button present in production but missing offline; and it is
 * shared vocabulary, the same kind of thing as the intent targets or nav keys.
 *
 * No runtime addition, deletion, or modification: the same problem shape as
 * cron, where every action carries a prompt plus a skill behind it, and
 * runtime registration would be an arbitrary prompt-injection surface.
 * Validation lives in the panel's registry, the only place that can see the L0
 * tool table.
 *
 * cron's write surface is already open to the founder cockpit with free-text
 * prompts, but that is an informed trade-off held up by never reaching the bot
 * surface and being founder-cockpit-only. Do not treat it as precedent for
 * relaxing this one: cron's form is filled in by a person one field at a time,
 * while the action catalog is chosen from by a bot — letting an LLM register
 * actions is the actual self-replicating injection surface.
 */
export const ACTION_FLOW_CATALOG: readonly ActionFlowDescriptor[] = [
  // ── Capture a thought ──────────────────────────────────────────────────
  //
  // Zero friction is a hard requirement, or capture dies: no title, no slug, no
  // confirmation dialog, no category to pick — type and hit enter, hence
  // direct_commit, skipping all three guidance steps.
  //
  // The only thing auto-attached is the context at the time (view plus
  // selection, already free in BotContext), so three weeks later you still
  // know what you were looking at.
  //
  // Given to a partner too: a collaborator dropping a thought is high value,
  // low risk — isolated directory, forced attribution, write-only.
  {
    schema_version: 1,
    id: "notebook.capture.fleeting",
    label: "记录杂思",
    domain: "memory",
    affinity: ["act", "home", "runs", "workitem", "projects"],
    when: "冒出一个想法、一句判断、一条根因,先接住,以后再整理。",
    runtime: "panel",
    tools: ["notebook.capture"],
    commits: ["notebook.capture"],
    audiences: ["founder", "partner"],
    direct_commit: true,
  },

  // ── Create a project ───────────────────────────────────────────────────
  //
  // The write path already exists; this action is only a guided shell around
  // it, turning "I want to do X" into a structured proposal with slug/title/
  // content/area/category/goals filled in.
  //
  // exposure/budget/status are deliberately absent from the intent contract,
  // and the guidance flow must not "helpfully remind the user" of them either.
  //
  // Clarification discipline: never ask what can be inferred from the
  // create-options response — area/category/related goal should all be pre-filled dropdowns.
  // Question count is this surface's friction, and friction decides whether
  // it gets used.
  {
    schema_version: 1,
    id: "project.create",
    label: "新建项目",
    domain: "project",
    affinity: ["act", "projects", "goals", "map"],
    when: "有一件要持续投入的事,需要在 OC 里立成项目并归到某个领域。",
    // zero model: area/category/related goal are all pre-filled dropdowns from
    // the create-options response, with no field needing the model to think
    runtime: "panel",
    tools: ["resource.read", "declaration.upsert"],
    commits: ["declaration.upsert"],
    audiences: ["founder"],
  },

  // ── Idea appraisal (must branch) ───────────────────────────────────────
  //
  //   appraise ─┬─ qualifies     → upsert a project, or create a WorkItem
  //             └─ does not     → capture{idea}, archived with why it was
  //                                judged not worth doing
  //
  // "Did not qualify" is a first-class exit, not a failure. Without this
  // branch every idea gets pushed into a project and this action becomes a
  // project factory — exactly what quota-bearing attention exists to prevent.
  //
  // Runs on hermes: it needs multiple follow-up turns, checking historical
  // conclusions, and comparing against quota — a textbook "needs to be
  // remembered" orchestration.
  {
    schema_version: 1,
    id: "idea.appraise",
    label: "idea 论证",
    domain: "goal",
    affinity: ["act", "goals", "projects", "home"],
    when: "有个想法,想判断值不值得占注意力;结论可能是做,也可能是明确不做。",
    runtime: "hermes",
    prompt:
      "创始人抛来一个 idea,判断它值不值得占注意力。" +
      "先查 notebook 里有没有同类结论(尤其『当时判断不做』的),再对照 areas 的注意力配额与在跑的项目。" +
      "★ 结论必须落到三个出口之一:立项(declaration.upsert)/ 拆成一件 WorkItem / " +
      "**明确不做**(notebook.capture 存档,写清为什么当时判断不做)。" +
      "『不做』是一等结论,不是失败 —— 每个 idea 都被推成项目才是这个流程失败。" +
      "落盘一律回座舱确认门,你只出结构化提案。",
    tools: [
      "recall.notebook",
      "resource.read",
      "declaration.upsert",
      "workitem.create",
      "notebook.capture",
    ],
    commits: ["declaration.upsert", "workitem.create", "notebook.capture"],
    audiences: ["founder"],
  },

  // ── Surface a conclusion ───────────────────────────────────────────────
  //
  // The one irreplaceable position in the whole system. Promoting a conclusion
  // from the stream into long-term memory needs a human gate, and the system
  // never had one until now.
  //
  // The cockpit is that gate — the only place in the system where a person is
  // actively judging something. The thought "don't do this again" that occurs
  // while unblocking a card or finishing a WorkItem currently dies in a card
  // comment nobody reads twice.
  //
  // Designed within the existing free-text-write restriction rather than
  // around it: a two-stage flow (the system drafts from a receipt, a person
  // edits and confirms), append-only, with forced provenance.
  {
    schema_version: 1,
    id: "notebook.deposit",
    label: "上浮结论",
    domain: "memory",
    // `runs` also carries receipt history; the record view is now a secondary
    // drawer on that page
    affinity: ["act", "runs", "workitem", "home"],
    when: "刚做完一次判断,把「以后别这么干」写成能被未来检索到的结论。",
    runtime: "hermes",
    prompt:
      "创始人刚做完一次判断,要把其中的教训上浮成未来能被检索到的结论。" +
      "依据当前 receipt / 卡上下文起草**一条**结论:一句话主张 + 触发条件 + 当时的依据。" +
      "先 recall.notebook 查有没有同类条目 —— 有就提议合并或修订,不要造重复。" +
      "★ 只起草,不落盘:上浮必须经人工门(这正是座舱存在的理由),你产出的是待人改与确认的草稿。" +
      "强制带 provenance(哪张卡/哪次回执),append-only,不改写既有条目。",
    tools: ["resource.read", "recall.notebook", "notebook.capture"],
    commits: ["notebook.capture"],
    audiences: ["founder"],
  },
] as const;

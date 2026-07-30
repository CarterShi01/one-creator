import {
  Activity, Bot, ChevronRight, Clock3, History, Mail, Plus, UserRound, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { TaskProjection } from "../../../contract/task";
import { DomainHeading } from "./DomainBits";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { taskKey } from "../task-key";
import { WorkItemLabels } from "./WorkItemLabels";
import { byWorkItemPriority, workItemLabel, workItemPriority, WORK_ITEM_ROW_DIMENSIONS } from "../work-item-labels";
import {
  HOLDER_LABEL, HOLDERS, holderOf, isHolderFilter, isLifecycleFilter, isNoteworthySubstate,
  LIFECYCLE_LABEL, lifecycleLensOf, matchesLifecycleLens,
  type LifecycleFilter, type LifecycleLens, type WorkItemHolder,
} from "../work-item-lifecycle";
import { useParam, useParamBatch } from "../url";

const STATE_LABEL: Record<TaskProjection["state"], string> = {
  TASK_STATE_UNSPECIFIED: "未知",
  TASK_STATE_SUBMITTED: "已提交",
  TASK_STATE_WORKING: "进行中",
  TASK_STATE_INPUT_REQUIRED: "等输入",
  TASK_STATE_AUTH_REQUIRED: "等授权",
  TASK_STATE_COMPLETED: "已完成",
  TASK_STATE_FAILED: "失败",
  TASK_STATE_CANCELED: "已取消",
  TASK_STATE_REJECTED: "已拒绝",
};

/**
 * 主镜头 = 生命周期。顺序按**例外优先**,不按时间顺序 —— 阻塞的排在推进中的前面。
 * `open`(未收束)是默认档:它是一个显式 chip,不是"终态默认不进列表"那种暗规矩。
 */
const LENSES: { key: LifecycleLens; label: string; hint: string }[] = [
  { key: "open", label: "未收束", hint: "还没了结的一切 —— 含未归因" },
  { key: "blocked", label: "阻塞", hint: "缺决定、授权、输入或依赖,推不动了" },
  { key: "working", label: "进行中", hint: "有人/有 Agent 正在推进" },
  { key: "queued", label: "待启动", hint: "已提交,还没真正开工" },
  { key: "done", label: "已完成", hint: "正常收束" },
  { key: "ended", label: "已终止", hint: "失败 / 取消 / 拒绝" },
  { key: "unknown", label: "未归因", hint: "源没给出可判的状态或持球者" },
];

/** 次级筛选 = 持球者。计数**跟随主镜头** —— 数字对不上,人就不再信它。 */
const HOLDER_ICON: Record<WorkItemHolder, LucideIcon> = {
  human: UserRound,
  agent: Bot,
  external: Clock3,
};

/** 未收束档里列表的分节顺序。选了具体一档时不分节 —— chip 本身就是标题。 */
const OPEN_SECTIONS: LifecycleFilter[] = ["blocked", "working", "queued", "unknown"];

export function TasksDomain({
  tasks,
  onOpenTask,
  onOpenRecords,
  onCreate,
  messageCounts,
  onOpenMessages,
}: {
  tasks: TaskProjection[] | null;
  onOpenTask: (task: TaskProjection) => void;
  onOpenRecords?: () => void;
  onCreate?: () => void;
  /** 工作项 id → 指向它的消息条数(见 message-links.ts) */
  messageCounts?: Map<string, number>;
  onOpenMessages?: (taskId: string) => void;
}) {
  // 筛选住在地址栏 —— "只看阻塞在我这儿的"要能被收藏、被后退、被 bot 的 ui.apply-filter 驱动
  const [stRaw] = useParam("st");
  const [holdRaw] = useParam("hold");
  const patch = useParamBatch();
  const lens: LifecycleLens = isLifecycleFilter(stRaw) ? stRaw : "open";
  const hold: WorkItemHolder | null = isHolderFilter(holdRaw) ? holdRaw : null;

  /*
   * 创建入口住在**这一页**,不在顶栏右上角。
   * 全局 `+新建` 逼人先在弹窗里回答"我要建的是工作项还是项目" —— 而人走到运行页时
   * 那个答案早就有了。把入口放回对象所在的页面,这一问就不存在。
   */
  const createAction = onCreate ? (
    <button type="button" className="oc-btn action-primary" onClick={onCreate}>
      <Plus size={13} aria-hidden />
      新建工作项
    </button>
  ) : undefined;
  const recordsAction = onOpenRecords ? (
    <button type="button" className="oc-btn oc-mobile-only" onClick={onOpenRecords}>
      <History size={13} aria-hidden />
      历史记录
    </button>
  ) : undefined;
  const headingActions = (createAction || recordsAction)
    ? <div className="flex items-center gap-2">{recordsAction}{createAction}</div>
    : undefined;

  if (tasks == null) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={headingActions} />
        <EmptyState icon={Activity} tone="bad" title="工作项源不可用" hint="系统没有把未知伪装成空列表。" />
      </section>
    );
  }

  if (tasks.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="运行" actions={headingActions} />
        <EmptyState icon={Activity} tone="good" title="当前没有工作项" hint="Brain 工作项 authority 已查询完成。" />
      </section>
    );
  }

  const select = (nextLens: LifecycleLens, nextHold: WorkItemHolder | null): void => {
    patch({ st: nextLens === "open" ? null : nextLens, hold: nextHold }, { replace: true });
  };

  const byLens = tasks.filter((task) => matchesLifecycleLens(task, lens));
  const visible = byWorkItemPriority(
    hold == null ? byLens : byLens.filter((task) => holderOf(task) === hold),
    (task) => task.labels,
  );
  // 终态没有持球者,那一排整排禁用只会像坏了 —— 直接不渲染
  const holderRowVisible = lens !== "done" && lens !== "ended";

  const sections = lens === "open"
    ? OPEN_SECTIONS
      .map((key) => ({ key, items: visible.filter((task) => lifecycleLensOf(task) === key) }))
      .filter((section) => section.items.length > 0)
    : [];

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="运行" actions={headingActions} />

      {/* 两排 chip:主镜头(生命周期)+ 次级筛选(持球者)。与收件箱、团队门户同一个范式 */}
      <div className="mb-0.5 flex flex-wrap items-center gap-1.5" role="group" aria-label="生命周期">
        {LENSES.map((item) => {
          const n = tasks.filter((task) => matchesLifecycleLens(task, item.key)).length;
          // 未归因不是任何一根轴上的坐标,是一条错误通道 —— 空的时候就该安静
          if (item.key === "unknown" && n === 0) return null;
          return (
            <button
              key={item.key}
              type="button"
              className="oc-lens"
              aria-pressed={lens === item.key}
              disabled={n === 0 && item.key !== "open"}
              title={item.hint}
              onClick={() => select(item.key, hold)}
            >
              {item.label}
              <span className="mono" style={{ color: "var(--muted)" }}>{n}</span>
            </button>
          );
        })}
      </div>

      {holderRowVisible && (
        <div className="mb-1 flex flex-wrap items-center gap-1.5" aria-label="持球者">
          <button
            type="button"
            className="oc-chip"
            aria-pressed={hold === null}
            onClick={() => select(lens, null)}
            title="不按持球者筛"
          >
            全部
          </button>
          {HOLDERS.map((holder) => {
            // 计数跟随主镜头 —— 否则选了「阻塞」后持球 chip 仍显全量数,点下去却是空的
            const n = byLens.filter((task) => holderOf(task) === holder).length;
            const Icon = HOLDER_ICON[holder];
            const urgent = holder === "human" && n > 0;
            return (
              <button
                key={holder}
                type="button"
                className="oc-chip"
                aria-pressed={hold === holder}
                disabled={n === 0}
                style={urgent && hold !== holder ? { color: "var(--warn)", borderColor: "var(--warn)" } : undefined}
                onClick={() => select(lens, hold === holder ? null : holder)}
                title={`只看${HOLDER_LABEL[holder]}持球的工作项`}
              >
                <Icon size={12} aria-hidden />
                {HOLDER_LABEL[holder]}
                <span className="mono" style={{ color: "var(--muted)" }}>{n}</span>
              </button>
            );
          })}
          {hold && (
            <button type="button" className="oc-btn ml-1" onClick={() => select(lens, null)}>
              <X size={12} aria-hidden />
              清除
            </button>
          )}
        </div>
      )}

      {visible.length === 0 ? (
        <EmptyState
          icon={Activity}
          tone="good"
          title="这一档现在是空的"
          hint="chip 上的数与列表来自同一份投影,不会各算各的。"
        />
      ) : lens === "open" ? (
        <div className="grid gap-5">
          {sections.map((section) => (
            <section key={section.key} className="grid gap-2" aria-label={LIFECYCLE_LABEL_OF(section.key)}>
              <div className="flex items-center gap-2">
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>
                  {LIFECYCLE_LABEL_OF(section.key)}
                </h2>
                <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{section.items.length}</span>
              </div>
              <div className="grid gap-2">
                {section.items.map((task) => (
                  <TaskRow
                    key={taskKey(task)}
                    task={task}
                    onOpen={() => onOpenTask(task)}
                    messageCount={messageCounts?.get(task.id) ?? 0}
                    onOpenMessages={onOpenMessages ? () => onOpenMessages(task.id) : undefined}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="grid gap-2">
          {visible.map((task) => (
            <TaskRow
              key={taskKey(task)}
              task={task}
              onOpen={() => onOpenTask(task)}
              messageCount={messageCounts?.get(task.id) ?? 0}
              onOpenMessages={onOpenMessages ? () => onOpenMessages(task.id) : undefined}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function LIFECYCLE_LABEL_OF(key: LifecycleFilter): string {
  return key === "unknown" ? "未归因" : LIFECYCLE_LABEL[key];
}

function TaskRow({
  task,
  onOpen,
  messageCount,
  onOpenMessages,
}: {
  task: TaskProjection;
  onOpen: () => void;
  messageCount: number;
  onOpenMessages?: () => void;
}) {
  const assigned = task.assigned_agent.state === "known" ? task.assigned_agent.ref.label : "未解析";
  const horizon = task.labels?.horizon;
  const lifecycle = lifecycleLensOf(task);
  const terminal = lifecycle === "done" || lifecycle === "ended";
  const holder = holderOf(task);
  const HolderIcon = holder ? HOLDER_ICON[holder] : null;
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{task.title}</strong>
          {/* 主镜头/分节已经说了生命周期;终态例外 ——「已终止」盖了三种 state,哪一种是信息 */}
          {terminal && <span className="oc-tag">{STATE_LABEL[task.state]}</span>}
          {/*
            exception-first:只有「等我」出声。Agent / 外部是常态,退成图标 + tooltip,
            不占对比度 —— 一行上每个 chip 都同样响亮时,等于一个都不响。
          */}
          {!terminal && holder === "human" && (
            <span className="oc-tag" style={{ color: "var(--warn)", borderColor: "var(--warn)" }}>
              <UserRound size={11} aria-hidden />
              等我
            </span>
          )}
          {!terminal && holder != null && holder !== "human" && HolderIcon && (
            <span
              className="oc-tag oc-holder-quiet"
              title={`${HOLDER_LABEL[holder]} 持球`}
              aria-label={`${HOLDER_LABEL[holder]} 持球`}
            >
              <HolderIcon size={11} aria-hidden />
            </span>
          )}
          {/* waiting-agent / waiting-external 与持球者说的是同一件事;只留回答"为什么卡住"的那几个 */}
          {!terminal && isNoteworthySubstate(task.substate) && (
            <span className="oc-tag mono">{task.substate}</span>
          )}
          {task.legacy && <span className="oc-tag">Legacy</span>}
          {/* 只上非常态值(关键/高/立即/尽快):常态值不该占列表行的对比度,详情页仍是全量 */}
          {!terminal && (
            <WorkItemLabels labels={task.labels} only={WORK_ITEM_ROW_DIMENSIONS} compact noteworthyOnly />
          )}
          {!terminal && workItemPriority(task.labels) == null && (
            <span
              className="oc-tag"
              style={{ color: "var(--muted)", borderColor: "var(--line)" }}
              title="缺影响或紧迫度,无法参与排序"
            >
              未分级
            </span>
          )}
        </div>
        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <span>{task.project.label}</span>
          <span>@{assigned}</span>
          {!terminal && horizon && <span>{workItemLabel(horizon)}</span>}
          {task.next_action && <span>下一步:{task.next_action.label}</span>}
          {task.updated_at && <time dateTime={task.updated_at}>{task.updated_at}</time>}
        </div>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {task.evidence[0] && <RefLink refItem={task.evidence[0]} />}
        {/*
          角标只是**指针**:点它去收件箱看那几条,绝不在运行页里内嵌消息列表 ——
          那就成了第二份收件箱。而且 triage 掉那几条,这一行照样停在原来的档里。
        */}
        {messageCount > 0 && onOpenMessages && (
          <button
            type="button"
            className="oc-tag oc-msg-badge"
            onClick={onOpenMessages}
            title={`${messageCount} 条消息指向这个工作项 —— 去收件箱看`}
            aria-label={`查看指向此工作项的 ${messageCount} 条消息`}
          >
            <Mail size={11} aria-hidden />
            {messageCount}
          </button>
        )}
        <button type="button" className="oc-icon-btn" onClick={onOpen} aria-label={`查看工作项详情:${task.title}`} title="查看工作项详情">
          <ChevronRight size={15} aria-hidden />
        </button>
      </div>
    </article>
  );
}

import {
  Activity, Bot, ChevronRight, CircleDot, CircleHelp, Clock3, History, Hourglass,
  Mail, OctagonAlert, Plus, UserRound, X,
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
  ACTIVE_LIFECYCLES, buildWorkItemMatrix, HOLDER_LABEL, HOLDERS, isHolderFilter, isLifecycleFilter,
  LIFECYCLE_LABEL, matchesWorkItemFilter, TERMINAL_LIFECYCLES, workItemCell,
  type LifecycleFilter, type WorkItemHolder, type WorkItemLifecycle, type WorkItemMatrix,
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

const LIFECYCLE_ICON: Record<WorkItemLifecycle, LucideIcon> = {
  blocked: OctagonAlert,
  working: CircleDot,
  queued: Hourglass,
  done: Activity,
  ended: Activity,
};

const HOLDER_ICON: Record<WorkItemHolder, LucideIcon> = {
  human: UserRound,
  agent: Bot,
  external: Clock3,
};

/** 列表分节顺序 = 矩阵行顺序。两处一个序,人不用在脑子里做第二次映射。 */
const SECTION_ORDER: (WorkItemLifecycle | "unknown")[] = [
  ...ACTIVE_LIFECYCLES, ...TERMINAL_LIFECYCLES, "unknown",
];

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
  const st: LifecycleFilter | null = isLifecycleFilter(stRaw) ? stRaw : null;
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

  const matrix = buildWorkItemMatrix(tasks);
  const select = (nextSt: LifecycleFilter | null, nextHold: WorkItemHolder | null): void => {
    patch({ st: nextSt, hold: nextHold }, { replace: true });
  };

  const visible = tasks.filter((task) => {
    if (!matchesWorkItemFilter(task, st, hold)) return false;
    // 无筛选时列表只放未终态与未归因:存量视图不该被已经了结的事撑满,
    // 终态的入口是矩阵那两行 —— 一个控件,不是两个。
    if (st == null) {
      const cell = workItemCell(task);
      if (cell !== null && !("holder" in cell)) return false;
    }
    return true;
  });

  const sections = SECTION_ORDER.map((key) => ({
    key,
    items: byWorkItemPriority(
      visible.filter((task) => {
        const cell = workItemCell(task);
        return key === "unknown" ? cell === null : cell !== null && cell.lifecycle === key;
      }),
      (task) => task.labels,
    ),
  })).filter((section) => section.items.length > 0);

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="运行" actions={headingActions} />

      <LifecycleMatrix matrix={matrix} st={st} hold={hold} onSelect={select} />

      {(st || hold) && (
        <div className="flex items-center gap-2">
          <span className="oc-tag" style={{ color: "var(--ink)", borderColor: "var(--accent)" }}>
            筛选:{st == null ? "全部状态" : st === "unknown" ? "未归因" : LIFECYCLE_LABEL[st]}
            {hold && ` × ${HOLDER_LABEL[hold]}`}
          </span>
          <button type="button" className="oc-btn" onClick={() => select(null, null)}>
            <X size={13} aria-hidden />
            清除筛选
          </button>
        </div>
      )}

      <div className="grid gap-5">
        {sections.length === 0 ? (
          <EmptyState
            icon={Activity}
            tone="good"
            title="这一格现在是空的"
            hint="矩阵里的数与列表来自同一份投影,不会各算各的。"
          />
        ) : sections.map((section) => {
          const label = section.key === "unknown" ? "未归因" : LIFECYCLE_LABEL[section.key];
          const Icon = section.key === "unknown" ? CircleHelp : LIFECYCLE_ICON[section.key];
          return (
            <section key={section.key} className="grid gap-2" aria-label={label}>
              <div className="flex items-center gap-2">
                <Icon
                  size={14}
                  aria-hidden
                  style={{ color: section.key === "blocked" ? "var(--warn)" : "var(--muted)" }}
                />
                <h2 className="m-0 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>{label}</h2>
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
          );
        })}
      </div>
    </section>
  );
}

/**
 * 状态矩阵。**只读索引,不是看板** —— 它只筛选,不接受拖动;
 * 改状态的权威仍然只有 Brain 的 Task authority。
 *
 * 行序是例外优先(阻塞 → 进行中 → 待启动)、列序是离我远近(等我 → Agent → 外部),
 * 于是 `阻塞 × 等我` 落在左上第一格 —— 那个数就是"我欠系统几件事"。
 *
 * 0 的格子 disabled 但不隐藏:藏起来会让排列每次刷新都跳,而"这一格今天是空的"本身就是信息。
 * 未归因是例外 —— 它不是任何一根轴上的坐标,而是一条错误通道,空的时候就该安静。
 */
function LifecycleMatrix({
  matrix,
  st,
  hold,
  onSelect,
}: {
  matrix: WorkItemMatrix;
  st: LifecycleFilter | null;
  hold: WorkItemHolder | null;
  onSelect: (st: LifecycleFilter | null, hold: WorkItemHolder | null) => void;
}) {
  const cellLabel = (count: number): string => (count > 0 ? String(count) : "·");
  return (
    <table className="oc-runmatrix" aria-label="工作项状态矩阵">
      <thead>
        <tr>
          <th scope="col"><span className="sr-only">生命周期</span></th>
          {HOLDERS.map((holder) => (
            <th key={holder} scope="col">
              <button
                type="button"
                aria-pressed={st == null && hold === holder}
                onClick={() => onSelect(null, hold === holder && st == null ? null : holder)}
                title={`只看${HOLDER_LABEL[holder]}持球的工作项`}
              >
                {HOLDER_LABEL[holder]}
              </button>
            </th>
          ))}
          <th scope="col" className="oc-runmatrix-sum">∑</th>
        </tr>
      </thead>
      <tbody>
        {ACTIVE_LIFECYCLES.map((lifecycle) => (
          <tr key={lifecycle}>
            <th scope="row">
              <button
                type="button"
                aria-pressed={st === lifecycle && hold == null}
                onClick={() => onSelect(st === lifecycle && hold == null ? null : lifecycle, null)}
                title={`只看${LIFECYCLE_LABEL[lifecycle]}的工作项`}
              >
                {LIFECYCLE_LABEL[lifecycle]}
              </button>
            </th>
            {HOLDERS.map((holder) => {
              const count = matrix.active[lifecycle][holder];
              const active = st === lifecycle && hold === holder;
              return (
                <td key={holder}>
                  <button
                    type="button"
                    disabled={count === 0}
                    aria-pressed={active}
                    data-warn={lifecycle === "blocked" && holder === "human" && count > 0 ? "1" : undefined}
                    onClick={() => onSelect(active ? null : lifecycle, active ? null : holder)}
                    aria-label={`${LIFECYCLE_LABEL[lifecycle]} × ${HOLDER_LABEL[holder]}:${count}`}
                  >
                    {cellLabel(count)}
                  </button>
                </td>
              );
            })}
            <td className="oc-runmatrix-sum mono">{cellLabel(matrix.activeRowTotal[lifecycle])}</td>
          </tr>
        ))}
      </tbody>
      <tbody className="oc-runmatrix-terminal">
        {TERMINAL_LIFECYCLES.map((lifecycle) => (
          <tr key={lifecycle}>
            <th scope="row">
              <button
                type="button"
                disabled={matrix.terminal[lifecycle] === 0}
                aria-pressed={st === lifecycle}
                onClick={() => onSelect(st === lifecycle ? null : lifecycle, null)}
                title={`只看${LIFECYCLE_LABEL[lifecycle]}的工作项`}
              >
                {LIFECYCLE_LABEL[lifecycle]}
              </button>
            </th>
            <td colSpan={HOLDERS.length} aria-hidden />
            <td className="oc-runmatrix-sum mono">{cellLabel(matrix.terminal[lifecycle])}</td>
          </tr>
        ))}
        {matrix.unattributed > 0 && (
          <tr>
            <th scope="row">
              <button
                type="button"
                aria-pressed={st === "unknown"}
                onClick={() => onSelect(st === "unknown" ? null : "unknown", null)}
                title="源没给出可判的状态或持球者"
              >
                未归因
              </button>
            </th>
            <td colSpan={HOLDERS.length} aria-hidden />
            <td className="oc-runmatrix-sum mono">{matrix.unattributed}</td>
          </tr>
        )}
      </tbody>
    </table>
  );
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
  const cell = workItemCell(task);
  const terminal = cell !== null && !("holder" in cell);
  const holder = cell !== null && "holder" in cell ? cell.holder : null;
  const HolderIcon = holder ? HOLDER_ICON[holder] : null;
  return (
    <article className="oc-run-row">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <strong className="truncate" style={{ color: "var(--ink)" }}>{task.title}</strong>
          {/* 分节已经说了生命周期,行上不重复 state;终态例外 ——「已终止」盖了三种 state,哪一种是信息 */}
          {terminal && <span className="oc-tag">{STATE_LABEL[task.state]}</span>}
          {!terminal && holder && HolderIcon && (
            <span
              className="oc-tag"
              style={holder === "human" ? { color: "var(--warn)", borderColor: "var(--warn)" } : undefined}
            >
              <HolderIcon size={11} aria-hidden />
              {HOLDER_LABEL[holder]}
            </span>
          )}
          {/* substate="unknown" 是**源没细化**,不是一种状态 —— 印成 chip 只是噪声 */}
          {!terminal && task.substate && task.substate !== "unknown" && (
            <span className="oc-tag mono">{task.substate}</span>
          )}
          {task.legacy && <span className="oc-tag">Legacy</span>}
          {/* 决策维度回答"该不该现在动它" —— 对已了结的事没有输入,终态行不显示 */}
          {!terminal && <WorkItemLabels labels={task.labels} only={WORK_ITEM_ROW_DIMENSIONS} compact />}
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
          那就成了第二份收件箱。而且 triage 掉那几条,这一行照样停在原来的格子里。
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

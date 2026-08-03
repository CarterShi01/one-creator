import { useEffect, useMemo, useState } from "react";
import { TopBar } from "./TopBar";
import { LeftRail } from "./LeftRail";
import { MessageDeck } from "./MessageDeck";
import { ActionDomain } from "./ActionDomain";
import { MapDomain } from "./MapDomain";
import { CronDomain } from "./CronDomain";
import { WorkItemsDomain } from "./WorkItemsDomain";
import { runKey } from "../run-key";
import { RunDetail } from "./RunDetail";
import { WorkItemDetail } from "./WorkItemDetail";
import { BoardCardDrawer } from "./BoardCardDrawer";
import { workItemKey } from "../workitem-key";
import { OnboardingDomain } from "./OnboardingDomain";
import { ShellError, ShellSkeleton } from "./ShellStates";
import { CommandPalette } from "./CommandPalette";
import { ChatRail } from "./ChatRail";
import { useChatOpen } from "../chat";
import { IntentComposer, type ComposerDraft } from "./IntentComposer";
import { CreateComposer, type CreationKind } from "./CreateComposer";
import { deriveDomainAttention } from "../attention";
import { useSnapshot } from "../useSnapshot";
import { useTheme } from "../theme";
import { useDensity } from "../density";
import { useTrend } from "../trend";
import { useMapView, useParam, useParamBatch, useView } from "../url";
import { DOMAINS, type DomainKey } from "../nav";
import {
  domainForResourceObject,
  formatResourceObjectRef,
  parseResourceObjectRef,
  type ResourceObjectRef,
} from "../resource-object";
import { LIVE_DEBUG, type PrincipalInfo } from "../api";
import { linkMessagesToWorkItems } from "../message-links";
import { executeUiAction } from "../actions/registry";

/**
 * CockpitShell:CSS grid 外壳,顶栏 + 左栏(220px)+ 主区 + **常驻对话栏**。
 * 契约:one-creator docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §4。
 *
 * M6 起数据来自 `GET /api/cockpit`(离线开发走 fixture,见 useSnapshot)。
 */
export function Shell({
  user,
  principal,
  loginBypass,
  onLogout,
}: {
  user: string | null;
  principal: PrincipalInfo;
  loginBypass: boolean;
  onLogout: () => void;
}) {
  const partner = principal.kind === "partner";
  const { theme, toggle: toggleTheme } = useTheme();
  const { density, toggle: toggleDensity } = useDensity();
  // 视图存在地址栏里(?v=team),不在组件内存里 —— 可收藏、可分享、后退键不再退出应用
  const [active, setActive] = useView();
  const [mapKind, setMapKind] = useMapView();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [chatOpen, setChatOpen] = useChatOpen();
  // ⌘K 每按一次 +1 —— 用计数器而不是布尔“请聚焦”标志:布尔要配一个“用完清零”
  // 的回调,而单调递增的数字天然幂等 —— 连按两次就是两次聚焦,不会漏。
  const [focusToken, setFocusToken] = useState(0);
  const [composer, setComposer] = useState<ComposerDraft | null>(null);
  // 创建器不再是全局开关,而是"哪个页面叫的它" —— kind 由调用方定,弹窗不再反问一遍。
  const [createKind, setCreateKind] = useState<CreationKind | null>(null);
  /*
   * 看板上被点开的那张卡。**不进 URL**:它是一次性的操作抽屉,不是视图位置 ——
   * 与 `WorkItemDetail` / `RunDetail` 里的 `selectedCard` 同一套做法,不另立门户。
   * 要带 `board`,因为卡详情端点认的是 `board + id`,只有 id 打不开。
   *
   * ⚠️ 与那两处有个**关键差别**:它们的 `selectedCard` 是组件内 state,组件一卸载就没了;
   *    而 Shell 从不卸载。只把渲染挂在 `active === "runs"` 上**不够** —— 切走再切回来
   *    (或按浏览器后退再前进)会凭空弹出上次点的那张卡。所以下面显式清。
   */
  const [boardCard, setBoardCard] = useState<{ board: string; cardId: string } | null>(null);
  const { status, snapshot, error, reload, offline } = useSnapshot();

  // 时间维度:把每份快照的几个标量记在本机,让"在变好还是变坏"有处可答(见 trend.ts 的自限)
  const trend = useTrend(snapshot);

  const attention = useMemo(
    () => (snapshot ? deriveDomainAttention(snapshot) : null),
    [snapshot],
  );

  /*
   * 消息 ↔ 工作项的双向指针。**在前端派生**,不让后端多发一个字段:
   * 两条清单已经在同一份快照里,链接是它们的纯函数;而且 web 只看得到
  * **已被裁剪过**的 messages 与 workitems —— partner 因此只可能连到自己看得见的工作项。
   */
  const messageLinks = useMemo(
    () => linkMessagesToWorkItems(
      snapshot?.messages ?? [], snapshot?.workitems ?? null, snapshot?.board_graphs ?? null,
    ),
    [snapshot],
  );

  // 意图撰写器要选"写到哪个项目的记忆",项目清单只有快照里有。
  // `board` 是给历史抽屉的项目筛选用的:回执可能只挂 `kanban://<board>/` 而没有
  // `project://` —— 没有这层映射,那些回执会被判成「无项目」。
  const projectOptions = useMemo(
    () =>
      (snapshot?.projects ?? [])
        .flatMap((g) => g.projects)
        .map((p) => ({ slug: p.slug, title: p.title, board: p.board })),
    [snapshot],
  );

  // 当前选中项 —— 对话栏的上下文之一。两个参数各管一半:
  //   `sel`  团队/基建频道的详情抽屉 · `area` 目标频道展开的那个领域
  // 从 URL 读而不是从组件内存提上来:选中态本来就住在地址栏(可深链可后退),
  // 再建一份就是第二处真相。
  const [selected] = useParam("sel");
  const [areaParam] = useParam("area");
  const [objectParam] = useParam("obj");
  const objectRef = parseResourceObjectRef(objectParam);
  const [runParam] = useParam("run");
  const [workitemParam] = useParam("workitem");
  const [legacyTaskParam] = useParam("task");
  /** 只用来在离开看板分辨率时关掉卡抽屉 —— 看板本身的参数解析在 WorkItemsDomain 里。 */
  const [boardViewParam] = useParam("bv");
  const setParams = useParamBatch();

  const openResourceObject = (ref: ResourceObjectRef) => {
    setParams({
      v: "map",
      kind: domainForResourceObject(ref),
      obj: formatResourceObjectRef(ref),
      group: null,
      area: null,
      sel: null,
      q: null,
    }, { replace: false });
  };

  const openResourceGroup = (domain: DomainKey, group: string) => {
    const patch: Record<string, string | null> = {
      v: "map",
      kind: domain,
      obj: null,
      area: null,
      sel: null,
      q: null,
      dim: null,
      group: null,
      lens: null,
      division: null,
      axis: null,
      bucket: null,
    };
    if (domain === "projects") {
      patch.dim = "category";
      patch.group = group;
    } else if (domain === "team") {
      patch.division = group;
    } else if (domain === "infra") {
      patch.axis = "bucket";
      patch.bucket = group;
    }
    setParams(patch, { replace: false });
  };

  /*
   * ⌘K / Ctrl+K → **聚焦对话栏**(收起则先展开)。
   *
   * ★ 这里原本写的是"它不常驻 —— bot 不占带宽,只在被叫时出现"。
   *   2026-07-27 创始人裁定对话栏常驻于右侧。但那句话背后的约束
   *   (opc-cockpit §2 原则四「目的性优先于陪伴」)**没被推翻** ——
   *   只是实现从"完全不在"变成"默认收起"。注释必须跟着改,否则下一个
   *   读代码的人会以为有人违规了。红线全文在 `ChatRail.tsx` 头部。
   *
   * ⌘P → 导航 palette。拆开的理由:palette 原先**兼两职**(问答 + 导航搜索),
   *   而"跳到某个频道"与"问系统"是两回事:前者确定性、即时、不花钱;
   *   后者要等模型、要计配额。合在一个入口里,人每次都得先判断自己要哪个。
   */
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey)) return;
      const k = e.key.toLowerCase();
      if (k === "k") {
        e.preventDefault();
        setChatOpen(true);
        setFocusToken((n) => n + 1);
      } else if (k === "p") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setChatOpen]);

  useEffect(() => {
    if (!partner) return;
    if (["goals", "team", "infra", "onboarding"].includes(active)
      || (active === "map" && mapKind !== "projects")) setMapKind("projects");
  }, [active, mapKind, partner, setMapKind]);

  // 换频道、或离开看板分辨率,就丢掉抽屉的选中卡。见 `boardCard` 声明处那段 ⚠️ ——
  // Shell 不卸载,不显式清就会在切回来时凭空弹窗(抽屉是 aria-modal,
  // 开着的时候连左栏都点不动,所以人唯一的出路是浏览器后退 —— 那条路必须干净)。
  useEffect(() => {
    setBoardCard(null);
  }, [active, boardViewParam]);

  if (status === "loading") return <ShellSkeleton />;
  // 从没拿到过快照才整屏报错;拿到过就继续显示旧的 + 顶栏的过期提示(§6)
  if (!snapshot || !attention) return <ShellError message={error ?? "未知错误"} onRetry={reload} />;

  const selectedRun = snapshot.runs?.find((run) => runKey(run) === runParam) ?? null;
  const selectedWorkItem = snapshot.workitems?.find(
    (item) => workItemKey(item) === (workitemParam || legacyTaskParam),
  ) ?? null;
  const openWorkItem = (item: NonNullable<typeof snapshot.workitems>[number]) => {
    setParams({ v: "workitem", workitem: workItemKey(item), task: null, run: null }, { replace: false });
  };
  const openWorkItemById = (id: string) => {
    setParams({ v: "workitem", workitem: id, task: null, run: null, wi: null }, { replace: false });
  };
  /** 从运行页带着作用域去收件箱。运行页的 st/hold 不跟着跑 —— 它们是另一面的坐标。 */
  const openMessagesForWorkItem = (id: string) => {
    setParams(
      { v: "home", wi: id, st: null, hold: null, workitem: null, task: null, run: null, obj: null },
      { replace: false },
    );
  };
  const openRun = (run: NonNullable<typeof snapshot.runs>[number]) => {
    setParams({ v: "run", run: runKey(run), workitem: null, task: null }, { replace: false });
  };

  return (
    // h-screen 而非 min-h-screen:外壳必须**被视口钉死**,主区才会内部滚动。
    // 用 min-h 的话外壳会被内容撑高、整页跟着滚,于是 sticky 的左栏只覆盖第一屏,
    // 往下一滚就露出页面底色 —— 那道白到灰的断口正是"排版碎了"的观感来源。
    //
    // data-chat 提到最外层:频道内的详情抽屉要根据它降级成覆盖式(见 index.css),
    // 而那些抽屉渲染在主区里 —— 标记必须在它们的祖先上。
    <div
      className="grid h-screen grid-rows-[auto_minmax(0,1fr)] overflow-hidden"
      data-chat={chatOpen ? "expanded" : "collapsed"}
    >
      <TopBar
        snapshot={snapshot}
        theme={theme}
        offline={offline}
        liveDebug={LIVE_DEBUG}
        staleError={status === "error" ? error : null}
        onToggleTheme={toggleTheme}
        density={density}
        onToggleDensity={toggleDensity}
        trend={trend}
        onOpenPalette={() => setPaletteOpen(true)}
        onReload={reload}
      />
      <div className="oc-layout">
        <LeftRail
          active={active}
          mapKind={mapKind}
          onSelect={setActive}
          onSelectDomain={setMapKind}
          onSelectGroup={openResourceGroup}
          onSelectObject={openResourceObject}
          attention={attention}
          snapshot={snapshot}
          selectedObject={objectRef}
          user={user}
          loginBypass={loginBypass}
          partner={partner}
          onLogout={onLogout}
        />
        <main className="oc-main min-w-0 overflow-auto">
          {active === "home" && (
            <MessageDeck
              messages={snapshot.messages}
              generatedAt={snapshot.generated_at}
              keyboard={!paletteOpen && composer === null}
              links={messageLinks}
              onOpenWorkItem={openWorkItemById}
              onOpenBoardCard={partner ? undefined : (board, cardId) => setBoardCard({ board, cardId })}
              onNote={partner ? undefined : (m) =>
                setComposer({
                  target: "memory",
                  slug: m.origin?.slug,
                  title: m.summary.slice(0, 80),
                })
              }
            />
          )}
          {active === "act" && (
            <ActionDomain
              view={active}
              selection={objectParam || selected || areaParam || undefined}
              partner={partner}
              onLaunchProject={partner ? undefined : () => setCreateKind("project")}
              onUiAction={(call) => executeUiAction(call, { snapshot, partner })}
            />
          )}
          {active === "runs" && (
            <WorkItemsDomain
              workitems={snapshot.workitems}
              boards={snapshot.boards_detail}
              graphs={snapshot.board_graphs}
              onOpenWorkItem={openWorkItem}
              onOpenBoardCard={(card, board) => setBoardCard({ board, cardId: card.id })}
              records={snapshot.records}
              recordProjects={projectOptions}
              onRemember={partner ? undefined : (candidate) => setComposer({
                target: "memory",
                slug: candidate.project,
                title: candidate.title,
                sourceRef: candidate.sourceRef,
              })}
              onCreate={partner ? undefined : () => setCreateKind("work-item")}
              messageCounts={messageLinks.countByWorkItem}
              onOpenMessages={openMessagesForWorkItem}
            />
          )}
          {active === "workitem" && (
            <WorkItemDetail
              item={selectedWorkItem}
              graphs={snapshot.board_graphs}
              canWrite={!partner}
              onChanged={reload}
              onOpenBoard={(id) => setParams(
                { v: "runs", bv: "board", wib: id, workitem: null, task: null }, { replace: false },
              )}
              // 回列表要把看板镜头**和作用域**一并清掉 —— `patchCurrentParams` 保留
              // 未提及的键:漏清 `bv` 会落回看板;漏清 `wib` 会让列表顶上挂一条
              // "只看工作项 X" 的横幅,而列表根本没按它筛 —— 那是界面在撒谎。
              onBack={() => setParams(
                { v: "runs", workitem: null, task: null, bv: null, wib: null }, { replace: true },
              )}
            />
          )}
          {active === "run" && (
            <RunDetail
              run={selectedRun}
              runs={snapshot.runs}
              graphs={snapshot.board_graphs}
              onBack={() => setParams({ v: "runs", run: null }, { replace: true })}
              onOpenRun={openRun}
              canWrite={!partner}
              onChanged={reload}
            />
          )}
          {active === "cron" && (
            <CronDomain jobs={snapshot.cron ?? null} canWrite={!partner} onChanged={reload} />
          )}
          {(active === "map" || DOMAINS.some((domain) => domain.key === active)) && (
            <MapDomain
              kind={active === "map" ? mapKind : active as DomainKey}
              snapshot={snapshot}
              objectRef={objectRef}
              onOpenObject={openResourceObject}
              onBackObject={() => setParams({ obj: null }, { replace: true })}
              sharedProjects={partner}
              onCreateProject={partner ? undefined : () => setCreateKind("project")}
              onTeamNote={partner ? undefined : (title) => setComposer({ target: "team", title })}
            />
          )}
          {active === "onboarding" && <OnboardingDomain />}
        </main>

        {/*
          常驻对话栏 —— 跨全部频道。它知道当前频道与选中项,
          每次提问自动带上"我在看什么" —— 两阶段分诊器因此不用从自然语言里猜 scope。
          选中项从 URL 取(`obj` 是统一资源对象地址;旧 `sel` / `area` 仍兼容已有深链),
          不另建一份组件内存 —— 否则就有两处"创始人选中了什么"的真相。
        */}
        <ChatRail
          open={chatOpen}
          onOpenChange={setChatOpen}
          view={active === "map" ? mapKind : active}
          selection={objectParam || selected || areaParam
            || (active === "workitem" ? selectedWorkItem?.id : undefined)
            || (active === "run" ? selectedRun?.source.board : undefined)}
          focusToken={focusToken}
          onRecordWritten={reload}
          onEscalate={(question) => {
            // 升舱:把浮窗那句话原样带进行动面。走 URL 而不是组件内存 ——
            // 这样它可被分享、可被后退,且不制造第二处"人刚才说了什么"的真相。
            setParams({ v: "act", seed: question }, { replace: false });
            setChatOpen(false);
          }}
          onUiAction={(call) => executeUiAction(call, { snapshot, partner })}
          readOnly={partner}
        />
      </div>

      {/*
        看板卡抽屉 —— 只在运行页挂载:抽屉不是视图位置,离开这个频道它就该消失,
        否则切回来会凭空弹出一张上次点的卡。写权限与其它两处一致(partner 只读)。
      */}
      {active === "runs" && boardCard && (
        <BoardCardDrawer
          board={boardCard.board}
          cardId={boardCard.cardId}
          canWrite={!partner}
          onClose={() => setBoardCard(null)}
          onChanged={reload}
        />
      )}

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={(key) => {
          if (DOMAINS.some((domain) => domain.key === key)) setMapKind(key as DomainKey);
          else setActive(key);
        }}
        snapshot={snapshot}
        onUiAction={(call) => executeUiAction(call, { snapshot, partner })}
        partner={partner}
        onCompose={partner ? undefined : () => {
          setPaletteOpen(false);
          setComposer({ target: "memory" });
        }}
      />

      {!partner && <IntentComposer
        open={composer !== null}
        draft={composer}
        projects={projectOptions}
        onClose={() => setComposer(null)}
        onRecordWritten={reload}
      />}
      {!partner && createKind && <CreateComposer
        open
        kind={createKind}
        snapshot={snapshot}
        onClose={() => setCreateKind(null)}
        onCreated={(kind, id) => {
          reload();
          if (kind === "work-item") {
            setParams({ v: "workitem", workitem: id, task: null, run: null, obj: null }, { replace: false });
          } else {
            setParams({
              v: "map",
              kind: "projects",
              obj: formatResourceObjectRef({ kind: "project", id }),
              task: null,
              run: null,
            }, { replace: false });
          }
        }}
      />}
    </div>
  );
}

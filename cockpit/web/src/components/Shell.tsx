import { lazy, Suspense, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { TopBar } from "./TopBar";
import { LeftRail } from "./LeftRail";
import { MessageDeck } from "./MessageDeck";
import { parseRunKey, runKey } from "../run-key";
import { BoardCardDrawer } from "./BoardCardDrawer";
import { workItemKey } from "../workitem-key";
import { TodayOverview } from "./TodayOverview";
import { CommandPalette } from "./CommandPalette";
import { IntentComposer, type ComposerDraft } from "./IntentComposer";
import { CreateComposer, type CreationKind } from "./CreateComposer";
import { deriveDomainAttention } from "../attention";
import { useTheme } from "../theme";
import { useDensity } from "../density";
import { useMapView, useParam, useParamBatch, useView } from "../url";
import { DOMAINS, type DomainKey } from "../nav";
import {
  domainForResourceObject,
  formatResourceObjectRef,
  parseResourceObjectRef,
  type ResourceObjectRef,
} from "../resource-object";
import { LIVE_DEBUG, dismissCandidate, type PrincipalInfo } from "../api";
import { useToast } from "../toast";
import { linkMessagesToWorkItems } from "../message-links";
import { workItemOwner } from "../work-item-labels";
import { executeUiAction } from "../actions/registry";
import {
  useAutomationQuery,
  useCreateOptionsQuery,
  useDeskQuery,
  useKnowledgeQuery,
  useOverviewQuery,
  useSpaceQuery,
  useResourceQuery,
  useSystemQuery,
  useWorkQuery,
  useWorkItemQuery,
  useRunQuery,
} from "../query/experience";
import { queryKeys } from "../query/keys";
import type { WorkItemProjection } from "../../../contract/work-item";
import type { RunProjection } from "../../../contract/run";

const ActionDomain = lazy(() => import("./ActionDomain").then((module) => ({ default: module.ActionDomain })));
const MapDomain = lazy(() => import("./MapDomain").then((module) => ({ default: module.MapDomain })));
const CronDomain = lazy(() => import("./CronDomain").then((module) => ({ default: module.CronDomain })));
const WorkItemsDomain = lazy(() => import("./WorkItemsDomain").then((module) => ({ default: module.WorkItemsDomain })));
const RunDetail = lazy(() => import("./RunDetail").then((module) => ({ default: module.RunDetail })));
const WorkItemDetail = lazy(() => import("./WorkItemDetail").then((module) => ({ default: module.WorkItemDetail })));
const DeskDomain = lazy(() => import("./DeskDomain").then((module) => ({ default: module.DeskDomain })));
const KnowledgeDomain = lazy(() => import("./KnowledgeDomain").then((module) => ({ default: module.KnowledgeDomain })));
const SystemDomain = lazy(() => import("./SystemDomain").then((module) => ({ default: module.SystemDomain })));
const RuntimeWorkbench = lazy(() => import("./RuntimeWorkbench").then((module) => ({ default: module.RuntimeWorkbench })));

/**
 * CockpitShell: the CSS grid shell — top bar, left column, main area.
 *
 * The shell owns navigation and overlays only. Each route owns its resource query.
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
  /*
   * The cockpit no longer splits capability by identity, so the earlier
   * partner-role branch is gone. `principal.kind` itself is still kept —
   * its only remaining use is gating token issuance, the one asymmetry left
   * after that change, no longer deciding what the UI shows. Isolation
   * between users lives on the data side: the private side emits a page
   * scoped and row-filtered by principal.
   */
  const { theme, toggle: toggleTheme } = useTheme();
  const { density, toggle: toggleDensity } = useDensity();
  // the view lives in the address bar, not component memory — bookmarkable,
  // shareable, and back no longer exits the app
  const [active, setActive] = useView();
  const [mapKind, setMapKind] = useMapView();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [composer, setComposer] = useState<ComposerDraft | null>(null);
  // the creator is no longer a global toggle but "whichever page invoked
  // it" — kind is set by the caller, so the dialog never asks again
  const [createKind, setCreateKind] = useState<CreationKind | null>(null);
  /*
   * The card opened from the board. Not placed in the URL: it is a one-off
   * action drawer, not a view position, the same treatment as the analogous
   * selected-card state elsewhere — no separate URL scheme for it. It
   * carries `board` because the card-detail endpoint keys on board + id; id
   * alone cannot open it.
   *
   * A key difference from those other cases: their selected-card state is
   * component-local and disappears when the component unmounts, while Shell
   * never unmounts. Gating render on the active view alone is not enough —
   * navigating away and back (or browser back then forward) would pop the
   * last-opened card back up out of nowhere. Hence the explicit clear below.
   */
  const [boardCard, setBoardCard] = useState<{ board: string; cardId: string } | null>(null);
  const toast = useToast();
  const queryClient = useQueryClient();
  const spaceActive = active === "map" || DOMAINS.some((domain) => domain.key === active);
  const overviewQuery = useOverviewQuery(active === "home");
  const workQuery = useWorkQuery(active === "runs");
  const spaceQuery = useSpaceQuery(spaceActive || paletteOpen);
  const automationQuery = useAutomationQuery(active === "cron");
  const knowledgeQuery = useKnowledgeQuery(active === "notebook" || active === "memory");
  const deskQuery = useDeskQuery(active === "desk");
  const systemQuery = useSystemQuery(active === "storage" || active === "onboarding");
  const createOptionsQuery = useCreateOptionsQuery(composer !== null || createKind !== null);
  const attention = useMemo(() => spaceQuery.data
    ? deriveDomainAttention(spaceQuery.data)
    : { goals: null, projects: null, team: null, infra: null }, [spaceQuery.data]);

  /*
   * The bidirectional pointer between messages and work items. Derived on
   * the frontend rather than adding a backend field: both lists already
   * live in the same page, and the link is a pure function of them —
   * and the web layer only ever sees messages and work items already
   * filtered by principal at page time.
   */
  const messageLinks = useMemo(
    () => linkMessagesToWorkItems(
      overviewQuery.data?.messages ?? [], overviewQuery.data?.workitems ?? null, null,
    ),
    [overviewQuery.data],
  );

  // the intent composer needs to pick which project's memory to write to,
  // and the project list only exists in the page. `board` is for the
  // history drawer's project filter: a receipt may carry only a board
  // reference and no project reference — without this mapping, such
  // receipts would be judged as belonging to no project
  const projectOptions = useMemo(
    () =>
      (createOptionsQuery.data?.projects ?? [])
        .flatMap((g) => g.projects)
        .map((p) => ({ slug: p.slug, title: p.title, board: p.board })),
    [createOptionsQuery.data],
  );

  // the current selection, part of the conversation's context. Two
  // params each cover half: sel for the team/infra channel's detail
  // drawer, area for the goal channel's expanded area. Read from the URL
  // rather than lifted from component memory — selection state already
  // lives in the address bar, and a second copy would be a second truth
  const [selected] = useParam("sel");
  const [areaParam] = useParam("area");
  const [objectParam] = useParam("obj");
  const objectRef = parseResourceObjectRef(objectParam);
  const resourceQuery = useResourceQuery(
    objectRef?.kind ?? "",
    objectRef?.id ?? "",
    spaceActive && objectRef !== null,
  );
  const [runParam] = useParam("run");
  const runRef = parseRunKey(runParam);
  const runQuery = useRunQuery(runRef?.board ?? "", runRef?.cardId ?? -1, active === "run");
  const [workitemParam] = useParam("workitem");
  const [legacyTaskParam] = useParam("task");
  const workItemQuery = useWorkItemQuery(
    workitemParam || legacyTaskParam,
    active === "workitem",
  );
  /** Used only to close the card drawer on leaving the board resolution —
  the board's own param parsing lives in WorkItemsDomain. */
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
   * Cmd/Ctrl+K jumps to the action plane, the cockpit's sole bot entry point.
   *
   * It used to focus a persistent chat rail. With that rail removed, this
   * shortcut has nowhere else to go and has degraded into plain
   * deterministic navigation. The keybinding itself is kept because muscle
   * memory outlives implementation — making it do nothing would be worse.
   *
   * Cmd/Ctrl+P opens the navigation palette. The split between the two keys
   * is unchanged and now cleaner: both are zero-model deterministic
   * navigation, neither ever waits on a model or spends quota.
   */
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey)) return;
      const k = e.key.toLowerCase();
      if (k === "k" || k === "p") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === "Enter") {
        e.preventDefault();
        setActive("act");
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setActive]);


  // switching channels, or leaving the board resolution, drops the drawer's
  // selected card — see the note where boardCard is declared: Shell never
  // unmounts, so without an explicit clear the card would pop back up out
  // of nowhere on return (the drawer is aria-modal, blocking even the left
  // column while open, so a person's only way out is browser back — that
  // path must be clean)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("v") !== "runs" || params.get("bv") !== "board") setBoardCard(null);
  }, [active, boardViewParam]);

  const selectedRun = runQuery.data?.run ?? null;
  const selectedWorkItem = workItemQuery.data?.item ?? null;
  const openWorkItem = (item: WorkItemProjection) => {
    setParams({ v: "workitem", workitem: workItemKey(item), task: null, run: null }, { replace: false });
  };
  const openWorkItemById = (id: string) => {
    setParams({ v: "workitem", workitem: id, task: null, run: null, wi: null }, { replace: false });
  };
  /** Carries scope from the run page into the inbox; the run page's own
  state/hold params do not carry over, since they belong to a different plane. */
  const openMessagesForWorkItem = (id: string) => {
    setParams(
      { v: "home", wi: id, st: null, hold: null, workitem: null, task: null, run: null, obj: null },
      { replace: false },
    );
  };
  const openRun = (run: RunProjection) => {
    setParams({ v: "run", run: runKey(run), workitem: null, task: null }, { replace: false });
  };
  const refreshOverview = () => void queryClient.invalidateQueries({ queryKey: queryKeys.overview });
  const refreshWork = () => void queryClient.invalidateQueries({ queryKey: queryKeys.work });
  const refreshRun = () => {
    if (runRef) void queryClient.invalidateQueries({ queryKey: queryKeys.run(runRef.board, runRef.cardId) });
  };
  const refreshWorkItem = () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.workItem(workitemParam || legacyTaskParam) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.work });
  };
  const refreshSpace = () => void queryClient.invalidateQueries({ queryKey: queryKeys.space });
  const refreshAutomation = () => void queryClient.invalidateQueries({ queryKey: queryKeys.automation });

  return (
    // fixed to the viewport height rather than min-height: the shell must be
    // pinned to the viewport so the main area scrolls internally. A
    // min-height shell would grow with content and scroll the whole page,
    // leaving the sticky left column covering only the first screen and
    // exposing the page background below it — that visible seam is what
    // "the layout broke" looks like.
    //
    // the chat-mode marker is lifted to the outermost element: channel
    // detail drawers need it to downgrade into an overlay, and those
    // drawers render inside the main area, so the marker must sit on an
    // ancestor of theirs
    <div
      className="grid h-screen grid-rows-[auto_minmax(0,1fr)] overflow-hidden"
      // with the chat rail removed there is no third column anymore, so
      // this is always collapsed. The attribute stays because several
      // grid/drawer rules in the stylesheet key off it; cleaning those up is
      // a styling refactor, not part of this retirement
      data-chat="collapsed"
    >
      <TopBar
        theme={theme}
        liveDebug={LIVE_DEBUG}
        onToggleTheme={toggleTheme}
        density={density}
        onToggleDensity={toggleDensity}
        onOpenPalette={() => setPaletteOpen(true)}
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
          page={spaceQuery.data ?? null}
          selectedObject={objectRef}
          user={user}
          loginBypass={loginBypass}
          onLogout={onLogout}
        />
        <main className="oc-main min-w-0 overflow-auto">
          <Suspense fallback={<div className="p-4 text-xs" role="status" style={{ color: "var(--muted)" }}>正在加载视图…</div>}>
          {active === "home" && (
            <PageState query={overviewQuery}>
            {overviewQuery.data && <>
              <TodayOverview
                page={overviewQuery.data}
                onOpenWorkItem={openWorkItem}
                onOpenSystem={() => setParams(
                  { v: "onboarding", system: "health" }, { replace: false },
                )}
              />
              <MessageDeck
                messages={overviewQuery.data.messages}
                generatedAt={overviewQuery.data.assembled_at}
                keyboard={!paletteOpen && composer === null}
                links={messageLinks}
                onOpenWorkItem={openWorkItemById}
                onOpenBoardCard={(board, cardId) => setBoardCard({ board, cardId })}
                onNote={(m) =>
                  setComposer({
                    target: "memory",
                    slug: m.origin?.slug,
                    title: m.summary.slice(0, 80),
                  })
                }
              />
            </>}
            </PageState>
          )}
          {active === "act" && (
            <ActionDomain
              view={active}
              selection={objectParam || selected || areaParam || undefined}
                  onLaunchProject={() => setCreateKind("project")}
            />
          )}
          {active === "runs" && (
            <PageState query={workQuery}>
            {workQuery.data && (
            <WorkItemsDomain
              workitems={workQuery.data.workitems}
              boards={workQuery.data.boards}
              graphs={workQuery.data.graphs}
              onOpenWorkItem={openWorkItem}
              onOpenBoardCard={(card, board) => setBoardCard({ board, cardId: card.id })}
              records={workQuery.data.records}
              recordProjects={projectOptions}
              onRemember={(candidate) => setComposer({
                target: "memory",
                slug: candidate.project,
                title: candidate.title,
                sourceRef: candidate.sourceRef,
              })}
              onCreate={() => setCreateKind("work-item")}
              messageCounts={messageLinks.countByWorkItem}
              onOpenMessages={openMessagesForWorkItem}
              me={principal.id}
            />
            )}
            </PageState>
          )}
          {active === "workitem" && (
            <PageState query={workItemQuery}>
            {workItemQuery.data && (
            <WorkItemDetail
              item={selectedWorkItem}
              graphs={workItemQuery.data.graph ? [workItemQuery.data.graph] : null}
              canWrite={selectedWorkItem != null && (
                principal.kind === "founder" || workItemOwner(selectedWorkItem) === principal.id
              )}
              onChanged={refreshWorkItem}
              onOpenBoard={(id) => setParams(
                { v: "runs", bv: "board", wib: id, workitem: null, task: null }, { replace: false },
              )}
              // returning to the list must clear both the board lens and the
              // scope, since the param patcher preserves any key not
              // mentioned — leaving the board-view param would fall back to
              // the board, and leaving the scope param would leave a "only
              // showing work item X" banner up while the list is not
              // actually filtered by it, which is the UI lying
              onBack={() => setParams(
                { v: "runs", workitem: null, task: null, bv: null, wib: null }, { replace: true },
              )}
            />
            )}
            </PageState>
          )}
          {active === "run" && (
            <PageState query={runQuery}>
            {runQuery.data && (
            <RunDetail
              run={selectedRun}
              runs={selectedRun ? [selectedRun] : []}
              graphs={runQuery.data.graph ? [runQuery.data.graph] : []}
              onBack={() => setParams({ v: "runs", run: null }, { replace: true })}
              onOpenRun={openRun}
              canWrite
              onChanged={refreshRun}
            />
            )}
            </PageState>
          )}
          {active === "cron" && (
            <PageState query={automationQuery}>
              {automationQuery.data && <CronDomain jobs={automationQuery.data.jobs} canWrite onChanged={refreshAutomation} />}
            </PageState>
          )}
          {active === "runtime" && <RuntimeWorkbench />}
          {(active === "map" || DOMAINS.some((domain) => domain.key === active)) && (
            <PageState query={objectRef ? resourceQuery : spaceQuery}>
            {(objectRef ? resourceQuery.data : spaceQuery.data) && (
            <MapDomain
              kind={active === "map" ? mapKind : active as DomainKey}
              page={(objectRef ? resourceQuery.data : spaceQuery.data)!}
              objectRef={objectRef}
              onOpenObject={openResourceObject}
              onBackObject={() => setParams({ obj: null }, { replace: true })}
              sharedProjects={false}
              onSelectKind={setMapKind}
              onCreateProject={() => setCreateKind("project")}
              // 撤下一条建议后立刻重取:候选是一次差集,不是一张存起来的清单,
              // 本地划掉一行会让界面和那个差集当场对不上。
              onDismissCandidate={(candidate) => {
                void dismissCandidate(candidate.machine, candidate.repo_root)
                  .then(() => {
                    toast({ message: "记下了 —— 以后不再问这个目录", tone: "ok",
                            key: "activity-dismiss" });
                    refreshSpace();
                  })
                  .catch(() => toast({ message: "没记下 —— 稍后再试", tone: "warn",
                                       key: "activity-dismiss" }));
              }}
              onTeamNote={(title) => setComposer({ target: "team", title })}
              // the project workspace's work-item tab lands on the same detail
              // view the tasks channel opens — one WorkItem surface, not two
              onOpenWorkItem={openWorkItemById}
            />
            )}
            </PageState>
          )}
          {(active === "notebook" || active === "memory") && (
            <PageState query={knowledgeQuery}>
              {knowledgeQuery.data && <KnowledgeDomain page={knowledgeQuery.data} initial={active === "notebook" ? "notebook" : "memory"} />}
            </PageState>
          )}
          {active === "desk" && <PageState query={deskQuery}>{deskQuery.data && <DeskDomain page={deskQuery.data} />}</PageState>}
          {(active === "storage" || active === "onboarding") && (
            <PageState query={systemQuery}>
              {systemQuery.data && <SystemDomain page={systemQuery.data} initial={active === "storage" ? "health" : "connections"} />}
            </PageState>
          )}
          </Suspense>
        </main>

        {/*
          The persistent chat rail has been removed.

          It was not a compromise at the time — navigation being naturally
          global and the canvas needing width were both legitimate reasons
          for it. But it ran on the local panel orchestrator, and that whole
          layer was retired; rebuilding a narrow-rail relay version would
          mean implementing the same conversation surface twice. The
          zero-write-permission boundary on the floating panel no longer
          needs code to enforce it either — it is structurally subsumed by
          the rule that a bot never executes a business-declaration write.

          Asking the system now has exactly one entry point: the relay chat
          in the action plane. The notion of "promoting" a conversation
          disappears along with it — with no narrow rail, there is nothing
          to promote from.
        */}
      </div>

      {/*
        the board card drawer, mounted only on the run page: the drawer is
        not a view position, so it must disappear on leaving this channel,
        or returning would pop the last-opened card back up out of nowhere.
        Write permissions match the other two instances of this pattern.
      */}
      {active === "runs" && boardCard && (
        <BoardCardDrawer
          board={boardCard.board}
          cardId={boardCard.cardId}
          canWrite
          onClose={() => setBoardCard(null)}
          onChanged={refreshWork}
        />
      )}

      {spaceQuery.data && <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        page={spaceQuery.data}
        onUiAction={(call) => executeUiAction(call, { page: spaceQuery.data! })}
        onCompose={() => {
          setPaletteOpen(false);
          setComposer({ target: "memory" });
        }}
      />}

      {<IntentComposer
        open={composer !== null}
        draft={composer}
        projects={projectOptions}
        onClose={() => setComposer(null)}
        onRecordWritten={refreshOverview}
      />}
      {createKind && createOptionsQuery.data && <CreateComposer
        open
        kind={createKind}
        page={createOptionsQuery.data}
        creatorSource={principal.kind === "founder" ? "founder" : "partner"}
        onClose={() => setCreateKind(null)}
        onCreated={(kind, id) => {
          void queryClient.invalidateQueries({ queryKey: kind === "work-item" ? queryKeys.work : queryKeys.space });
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

function PageState({ query, children }: {
  query: { isPending: boolean; isError: boolean; error: Error | null; refetch: () => unknown };
  children: ReactNode;
}) {
  if (query.isPending) return <div className="p-4 text-xs" role="status" style={{ color: "var(--muted)" }}>正在读取页面资源…</div>;
  if (query.isError) return (
    <section className="oc-page" role="alert">
      <h1 className="oc-page-title">这个页面暂时不可用</h1>
      <p className="oc-muted">{query.error?.message ?? "资源查询失败"}。其他页面仍可继续使用。</p>
      <button type="button" className="oc-btn" onClick={() => void query.refetch()}>重试这个页面</button>
    </section>
  );
  return children;
}

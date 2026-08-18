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
import { NotebookDomain } from "./NotebookDomain";
import { MemoryDomain } from "./MemoryDomain";
import { DeskDomain } from "./DeskDomain";
import { StorageHealthDomain } from "./StorageHealthDomain";
import { OnboardingDomain } from "./OnboardingDomain";
import { ShellError, ShellSkeleton } from "./ShellStates";
import { CommandPalette } from "./CommandPalette";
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
import { LIVE_DEBUG, dismissCandidate, type PrincipalInfo } from "../api";
import { useToast } from "../toast";
import { linkMessagesToWorkItems } from "../message-links";
import { executeUiAction } from "../actions/registry";

/**
 * CockpitShell: the CSS grid shell — top bar, left column, main area.
 *
 * Data comes from a live cockpit API endpoint (offline development uses the
 * fixture, see useSnapshot).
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
   * between users lives on the data side: the private side emits a snapshot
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
  const { status, snapshot, error, reload, offline } = useSnapshot();
  const toast = useToast();

  // the time dimension: a few scalars from each snapshot are kept locally,
  // giving "getting better or worse" somewhere to be answered
  const trend = useTrend(snapshot);

  const attention = useMemo(
    () => (snapshot ? deriveDomainAttention(snapshot) : null),
    [snapshot],
  );

  /*
   * The bidirectional pointer between messages and work items. Derived on
   * the frontend rather than adding a backend field: both lists already
   * live in the same snapshot, and the link is a pure function of them —
   * and the web layer only ever sees messages and work items already
   * filtered by principal at snapshot time.
   */
  const messageLinks = useMemo(
    () => linkMessagesToWorkItems(
      snapshot?.messages ?? [], snapshot?.workitems ?? null, snapshot?.board_graphs ?? null,
    ),
    [snapshot],
  );

  // the intent composer needs to pick which project's memory to write to,
  // and the project list only exists in the snapshot. `board` is for the
  // history drawer's project filter: a receipt may carry only a board
  // reference and no project reference — without this mapping, such
  // receipts would be judged as belonging to no project
  const projectOptions = useMemo(
    () =>
      (snapshot?.projects ?? [])
        .flatMap((g) => g.projects)
        .map((p) => ({ slug: p.slug, title: p.title, board: p.board })),
    [snapshot],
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
  const [runParam] = useParam("run");
  const [workitemParam] = useParam("workitem");
  const [legacyTaskParam] = useParam("task");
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
      if (k === "k") {
        e.preventDefault();
        setActive("act");
      } else if (k === "p") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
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

  if (status === "loading") return <ShellSkeleton />;
  // a full-screen error only for never having received a snapshot; once one
  // has been received, keep showing the stale one plus a top-bar staleness notice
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
  /** Carries scope from the run page into the inbox; the run page's own
  state/hold params do not carry over, since they belong to a different plane. */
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
              onOpenBoardCard={(board, cardId) => setBoardCard({ board, cardId })}
              onNote={(m) =>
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
                  onLaunchProject={() => setCreateKind("project")}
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
          {active === "workitem" && (
            <WorkItemDetail
              item={selectedWorkItem}
              graphs={snapshot.board_graphs}
              canWrite
              onChanged={reload}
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
          {active === "run" && (
            <RunDetail
              run={selectedRun}
              runs={snapshot.runs}
              graphs={snapshot.board_graphs}
              onBack={() => setParams({ v: "runs", run: null }, { replace: true })}
              onOpenRun={openRun}
              canWrite
              onChanged={reload}
            />
          )}
          {active === "cron" && (
            <CronDomain jobs={snapshot.cron ?? null} canWrite onChanged={reload} />
          )}
          {(active === "map" || DOMAINS.some((domain) => domain.key === active)) && (
            <MapDomain
              kind={active === "map" ? mapKind : active as DomainKey}
              snapshot={snapshot}
              objectRef={objectRef}
              onOpenObject={openResourceObject}
              onBackObject={() => setParams({ obj: null }, { replace: true })}
              sharedProjects={false}
              onCreateProject={() => setCreateKind("project")}
              // 撤下一条建议后立刻重取:候选是一次差集,不是一张存起来的清单,
              // 本地划掉一行会让界面和那个差集当场对不上。
              onDismissCandidate={(candidate) => {
                void dismissCandidate(candidate.machine, candidate.repo_root)
                  .then(() => {
                    toast({ message: "记下了 —— 以后不再问这个目录", tone: "ok",
                            key: "activity-dismiss" });
                    reload();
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
          {active === "notebook" && <NotebookDomain snapshot={snapshot} />}
          {active === "memory" && <MemoryDomain snapshot={snapshot} />}
          {active === "desk" && <DeskDomain snapshot={snapshot} />}
          {active === "storage" && <StorageHealthDomain snapshot={snapshot} />}
          {active === "onboarding" && <OnboardingDomain />}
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
          onChanged={reload}
        />
      )}

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        snapshot={snapshot}
        onUiAction={(call) => executeUiAction(call, { snapshot })}
        onCompose={() => {
          setPaletteOpen(false);
          setComposer({ target: "memory" });
        }}
      />

      {<IntentComposer
        open={composer !== null}
        draft={composer}
        projects={projectOptions}
        onClose={() => setComposer(null)}
        onRecordWritten={reload}
      />}
      {createKind && <CreateComposer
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

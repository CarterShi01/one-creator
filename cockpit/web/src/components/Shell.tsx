import { lazy, Suspense, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { TopBar } from "./TopBar";
import { LeftRail } from "./LeftRail";
import { MessageDeck } from "./MessageDeck";
import { TodayOverview } from "./TodayOverview";
import { CommandPalette } from "./CommandPalette";
import { IntentComposer, type ComposerDraft } from "./IntentComposer";
import { CreateComposer, type CreationKind } from "./CreateComposer";
import { deriveDomainAttention } from "../attention";
import { useTheme } from "../theme";
import { useDensity } from "../density";
import { useMapView, useParam, useParamBatch, useSearchParams, useView } from "../url";
import { DOMAINS, type DomainKey } from "../nav";
import {
  domainForResourceObject,
  formatResourceObjectRef,
  parseResourceObjectRef,
  semanticRefForResourceObject,
  type ResourceObjectRef,
} from "../resource-object";
import { LIVE_DEBUG, type PrincipalInfo } from "../api";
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
} from "../query/experience";
import { queryKeys } from "../query/keys";

const AssistantDomain = lazy(() => import("./AssistantDomain").then((module) => ({ default: module.AssistantDomain })));
const MapDomain = lazy(() => import("./MapDomain").then((module) => ({ default: module.MapDomain })));
const DeskDomain = lazy(() => import("./DeskDomain").then((module) => ({ default: module.DeskDomain })));
const KnowledgeDomain = lazy(() => import("./KnowledgeDomain").then((module) => ({ default: module.KnowledgeDomain })));
const SystemDomain = lazy(() => import("./SystemDomain").then((module) => ({ default: module.SystemDomain })));
const WorkbenchDomain = lazy(() => import("./WorkbenchDomain").then((module) => ({ default: module.WorkbenchDomain })));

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
  const [assistantParam] = useParam("assistant", { defaultValue: "chat" });
  const routeParams = useSearchParams();
  const assistantTab = routeParams.get("v") === "cron" ? "automation" : assistantParam;
  const systemTab = routeParams.get("system") ?? "connections";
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
  const queryClient = useQueryClient();
  const spaceActive = active === "map" || DOMAINS.some((domain) => domain.key === active);
  const overviewQuery = useOverviewQuery(active === "home");
  const spaceQuery = useSpaceQuery(spaceActive || paletteOpen);
  const automationQuery = useAutomationQuery(active === "assistant" && assistantTab === "automation");
  const knowledgeQuery = useKnowledgeQuery(active === "notebook" || active === "memory");
  const deskQuery = useDeskQuery(active === "onboarding" && systemTab === "files");
  const systemQuery = useSystemQuery(active === "storage" || active === "onboarding");
  const createOptionsQuery = useCreateOptionsQuery(composer !== null || createKind !== null);
  const attention = useMemo(() => spaceQuery.data
    ? deriveDomainAttention(spaceQuery.data)
    : { goals: null, projects: null, team: null, infra: null }, [spaceQuery.data]);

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
  const actionTargetRef = objectRef
    ? semanticRefForResourceObject(objectRef)
    : selected.includes("://") ? selected
      : areaParam ? `area://${areaParam}` : undefined;
  const resourceQuery = useResourceQuery(
    objectRef?.kind ?? "",
    objectRef?.id ?? "",
    spaceActive && objectRef !== null,
  );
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
      ptab: null,
      task: null,
      doc: null,
      intent: null,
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
        setActive("assistant");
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
  const refreshOverview = () => void queryClient.invalidateQueries({ queryKey: queryKeys.overview });
  const refreshAutomation = () => void queryClient.invalidateQueries({ queryKey: queryKeys.automation });

  return (
    // fixed to the viewport height rather than min-height: the shell must be
    // pinned to the viewport so the main area scrolls internally. A
    // min-height shell would grow with content and scroll the whole page,
    // leaving the sticky left column covering only the first screen and
    // exposing the page background below it — that visible seam is what
    // "the layout broke" looks like.
    <div
      className="grid h-screen grid-rows-[auto_minmax(0,1fr)] overflow-hidden"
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
                onOpenMessages={(lens) => setParams({ act: lens, mode: "list" }, { replace: true })}
              />
              <MessageDeck
                messages={overviewQuery.data.messages}
                generatedAt={overviewQuery.data.assembled_at}
                keyboard={!paletteOpen && composer === null}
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
          {active === "assistant" && (
            <AssistantDomain
              automationQuery={automationQuery}
              onAutomationChanged={refreshAutomation}
              actionTargetRef={actionTargetRef}
              onLaunchProject={() => setCreateKind("project")}
            />
          )}
          {active === "workbench" && <WorkbenchDomain />}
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
              onTeamNote={(title) => setComposer({ target: "team", title })}
            />
            )}
            </PageState>
          )}
          {(active === "notebook" || active === "memory") && (
            <PageState query={knowledgeQuery}>
              {knowledgeQuery.data && <KnowledgeDomain page={knowledgeQuery.data} initial={active === "notebook" ? "notebook" : "memory"} />}
            </PageState>
          )}
          {(active === "storage" || active === "onboarding") && (
            <PageState query={systemQuery}>
              {systemQuery.data && <SystemDomain
                page={systemQuery.data}
                initial={active === "storage" ? "health" : "connections"}
                files={(
                  <PageState query={deskQuery}>
                    {deskQuery.data && <DeskDomain page={deskQuery.data} embedded />}
                  </PageState>
                )}
              />}
            </PageState>
          )}
          </Suspense>
        </main>

        {/*
          Agent interaction lives in the browser-direct execution surface.
          Keeping this shell free of chat/session state prevents Cockpit from
          becoming a second runtime client and authority.
        */}
      </div>

      {/*
        the board card drawer, mounted only on the run page: the drawer is
        not a view position, so it must disappear on leaving this channel,
        or returning would pop the last-opened card back up out of nowhere.
        Write permissions match the other two instances of this pattern.
      */}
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
        onCreated={(_kind, id) => {
          void queryClient.invalidateQueries({ queryKey: queryKeys.space });
          setParams({
            v: "map", kind: "projects",
            obj: formatResourceObjectRef({ kind: "project", id }),
          }, { replace: false });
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

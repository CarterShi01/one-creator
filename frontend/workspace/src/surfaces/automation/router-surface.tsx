import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type {
  AutomationOverview, Autonomy, DefinitionDraft, Handling, MessageType, RouterCandidate,
} from "@oc/contract/automation";
import { F10SettingsAdmission } from "@/floorplans";
import { EvidenceFooter, IdentityBand, Skeleton } from "@/ui";
import { Menu } from "@/ui/primitives";
import { agentQueries, hubApi, hubQueries, instantLabel, invalidateAfterReceipt, queryKeys, useAfterPrimary } from "@/query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { getPlatformBridge } from "@/platform/runtime";
import { agoLabel, autonomyLabel, decisionSentence, handlingLabel, healthLabel, intervalLabel, withEndpoint } from "./hub-labels";
import { messagesHref } from "./messages-surface";
import { runningHref } from "./running-surface";
import { ROUTER_HREF } from "./start-strip";
import "./hub-surface.css";
const HANDLINGS: readonly Handling[] = ["record", "tell", "ask", "auto"];
const AUTONOMIES: readonly Autonomy[] = ["relay", "ask", "auto"];

function draftOf(overview: AutomationOverview): DefinitionDraft {
  const { direction, talk, notes, autonomy, types } = overview.definition;
  return { direction, talk, notes, autonomy, types };
}

function sameDraft(left: DefinitionDraft, right: DefinitionDraft): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function typeId(name: string, taken: ReadonlySet<string>): string {
  let index = taken.size + 1;
  while (taken.has(`type-${index}`)) index += 1;
  return name ? `type-${index}` : `type-${index}`;
}

function TypeEditor({ types, onChange }: { readonly types: readonly MessageType[]; readonly onChange: (types: readonly MessageType[]) => void }) {
  const patch = (id: string, change: Partial<MessageType>) => onChange(types.map((type) => type.id === id ? { ...type, ...change } : type));
  const add = () => onChange([...types.filter((type) => type.id !== "unclassified"),
    { id: typeId("", new Set(types.map((type) => type.id))), name: "新类型", when: "", sources: [], handling: "tell", project: "" },
    ...types.filter((type) => type.id === "unclassified")]);
  return <div className="oc-hub-types">
    {types.map((type) => <fieldset key={type.id} data-fallback={type.id === "unclassified" || undefined}>
      <label><span>名字</span><input value={type.name} maxLength={40} onChange={(event) => patch(type.id, { name: event.target.value })} /></label>
      <label><span>什么算这一类</span><input value={type.when} maxLength={400} placeholder="用一句话告诉中控" onChange={(event) => patch(type.id, { when: event.target.value })} /></label>
      <label><span>怎么处理</span><select value={type.handling} onChange={(event) => patch(type.id, { handling: event.target.value as Handling })}>
        {HANDLINGS.map((handling) => <option key={handling} value={handling}>{handlingLabel[handling]}</option>)}</select></label>
      {type.sources.length ? <small>固定来源 {type.sources.length} 个，不需要中控判断</small> : <small>由中控按上面这句话判断</small>}
      {type.id === "unclassified" ? <small>兜底类型，不能删除</small>
        : <button type="button" onClick={() => onChange(types.filter((item) => item.id !== type.id))}>删除</button>}
    </fieldset>)}
    <button type="button" onClick={add}>＋ 加一个类型</button>
  </div>;
}

function Definition({ overview }: { readonly overview: AutomationOverview }) {
  const saved = useMemo(() => draftOf(overview), [overview]);
  const [draft, setDraft] = useState<DefinitionDraft>(saved);
  const [showHistory, setShowHistory] = useState(false);
  const version = overview.definition.version;
  // A newer saved version replaces an untouched draft; edits in progress are kept.
  useEffect(() => { setDraft(saved); }, [version]); // eslint-disable-line react-hooks/exhaustive-deps
  const history = useQuery({ ...hubQueries.definitions(), enabled: showHistory });
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all]);
  const save = useMutation({ mutationFn: () => hubApi.saveDefinition(version, draft), onSuccess: refresh });
  const restore = useMutation({ mutationFn: (target: number) => hubApi.restoreDefinition(target), onSuccess: refresh });
  const dirty = !sameDraft(draft, saved);
  const set = (change: Partial<DefinitionDraft>) => setDraft((current) => ({ ...current, ...change }));
  return <section className="oc-hub-definition" aria-labelledby="hub-definition-title">
    <p id="hub-definition-title">中控每次值守都先读这里。写给它看的话，用平常的句子就行。</p>
    <label><span>方向</span><small>现在的主线、这周要落的事、明确不做的事。</small>
      <textarea rows={4} value={draft.direction} maxLength={4000} placeholder="例如：这周只做官网改版。不接新需求。" onChange={(event) => set({ direction: event.target.value })} /></label>
    <label><span>怎么跟我说话</span>
      <textarea rows={3} value={draft.talk} maxLength={2000} onChange={(event) => set({ talk: event.target.value })} /></label>
    <label><span>其他约定</span>
      <textarea rows={3} value={draft.notes} maxLength={4000} placeholder="想到什么写什么" onChange={(event) => set({ notes: event.target.value })} /></label>
    <fieldset className="oc-hub-autonomy"><legend>自主程度</legend>
      {AUTONOMIES.map((autonomy) => <label key={autonomy}><input type="radio" name="hub-autonomy" checked={draft.autonomy === autonomy} onChange={() => set({ autonomy })} />
        <span><strong>{autonomyLabel[autonomy].title}</strong><small>{autonomyLabel[autonomy].detail}</small></span></label>)}
    </fieldset>
    <div><h3>分类</h3><small>进来的每条消息都会归到一类，按那一类的方式处理。</small>
      <TypeEditor types={draft.types} onChange={(types) => set({ types })} /></div>
    <footer className="oc-hub-savebar" data-dirty={dirty || undefined}>
      {dirty ? <><span>有改动还没保存</span>
        <button type="button" disabled={save.isPending} onClick={() => setDraft(saved)}>放弃改动</button>
        <button type="button" data-primary disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "正在保存…" : "保存"}</button></> : null}
      <button type="button" onClick={() => setShowHistory((open) => !open)}>{showHistory ? "收起历史" : "历史版本"}</button>
    </footer>
    {save.isError ? <p role="alert">{save.error instanceof Error && save.error.message.includes("409") ? "别处已经保存了新的版本。刷新后再改。" : "没有保存成功，请再试一次。"}</p> : null}
    {showHistory ? <ol className="oc-hub-history">{history.isPending ? <li>正在读取…</li>
      : !history.data?.length ? <li>还没有保存过。</li>
        : history.data.map((item) => <li key={item.version}><span>第 {item.version} 版 · {instantLabel(item.saved_at)} · {autonomyLabel[item.autonomy].title}</span>
          {item.version === version ? <small>当前</small>
            : <button type="button" disabled={restore.isPending || dirty} onClick={() => restore.mutate(item.version)}>恢复这一版</button>}</li>)}</ol> : null}
  </section>;
}

/** A sentence for an Agent, shown in full before it is copied (5.1 rule 4). */
function Sentence({ sentence, onCopy, label = "复制" }: { readonly sentence: string; readonly onCopy?: () => void; readonly label?: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => setCopied(false), [sentence]);
  return <div className="oc-hub-sentence"><p>{sentence}</p>
    <button type="button" onClick={() => {
      onCopy?.();
      void getPlatformBridge().copyText(sentence).then(() => setCopied(true)).catch(() => undefined);
    }}>{copied ? "已复制" : label}</button></div>;
}

/** One Agent to keep watch: pick it, copy the one sentence, allow it once in the browser. */
function Connect({ page, endpoint }: { readonly page: AutomationOverview; readonly endpoint: string | undefined }) {
  const [agent, setAgent] = useState(page.intent?.agent ?? "");
  const [sentences, setSentences] = useState<Readonly<Record<string, string>>>({});
  // Picking an Agent records the intent (the next connection allowed may be the
  // router) and returns the sentence the server words for that Agent.
  const intent = useMutation({
    mutationFn: (choice: string) => hubApi.seatIntent(choice),
    onSuccess: (result, choice) => setSentences((current) => ({ ...current, [choice]: result.sentence })),
  });
  const pick = (choice: string) => { setAgent(choice); if (choice) intent.mutate(choice); };
  const sentence = withEndpoint(sentences[agent] ?? page.sentence, endpoint);
  return <div className="oc-hub-connect">
    <label className="oc-hub-field"><span>选一个 Agent</span>
      <select value={agent} onChange={(event) => pick(event.target.value)}>
        <option value="">请选择</option>
        {page.agents.map((choice) => <option key={choice.id} value={choice.id}>{choice.name}</option>)}
      </select></label>
    <div className="oc-hub-field"><span>把这句话发给它</span>
      <Sentence sentence={sentence} onCopy={() => intent.mutate(agent || "other")} />
      <small>它会打开浏览器请你同意一次，在那一页选「当我的中控」。</small></div>
    {intent.isError ? <p role="alert">没有记下你的选择，复制的话仍然可以用；同意时在那一页选「当我的中控」即可。</p> : null}
  </div>;
}

function Candidates({ candidates, busy, onPick }: {
  readonly candidates: readonly RouterCandidate[];
  readonly busy: boolean;
  readonly onPick: (candidate: RouterCandidate) => void;
}) {
  const others = candidates.filter((candidate) => !candidate.is_router);
  if (!others.length) return null;
  return <section className="oc-hub-field" aria-labelledby="hub-candidates-title"><span id="hub-candidates-title">已经接入的 Agent</span>
    <ul className="oc-hub-candidates">{others.map((candidate) => <li key={candidate.client_id}>
      <div><strong>{candidate.label}</strong><small>{candidate.last_seen_at ? `${agoLabel(candidate.last_seen_at)}来过` : "还没有来过"}</small></div>
      <button type="button" disabled={busy} onClick={() => onPick(candidate)}>设为中控</button>
    </li>)}</ul></section>;
}

function since(value: string | null | undefined): string {
  return agoLabel(value).replace(/前$/, "");
}

/** The one status line and its fix, per state (5.3). */
function Status({ page, endpoint, busy, onResume }: {
  readonly page: AutomationOverview; readonly endpoint: string | undefined; readonly busy: boolean; readonly onResume: () => void;
}) {
  const seat = page.seat!;
  const every = intervalLabel(page.interval_seconds ?? page.expected_interval_seconds);
  const line = page.health === "on" ? <><strong>{seat.label} 正在值守</strong><small>{every}来一次 · {agoLabel(seat.last_check_in_at)}来过</small></>
    : page.health === "waiting" ? <strong>已把 {seat.label} 设为中控，它还没来过。</strong>
      : page.health === "slow" ? <strong>{seat.label} 在值守，但{every}才来一次。不到 10 分钟就要处理的事会先到你这里。</strong>
        : page.health === "absent" ? <strong>{seat.label} 已经 {since(seat.last_check_in_at)}没来了。这期间的事都直接到了你这里。</strong>
          : <strong>值守已暂停，所有事直接到你这里。</strong>;
  return <>
    <p className="oc-hub-status__line" data-health={page.health}><i aria-hidden="true" />{line}</p>
    {page.health === "waiting" ? <div className="oc-hub-fix"><small>如果它已经连上了，对它说这句话，它就开始值守：</small>
      <Sentence sentence={withEndpoint(page.duty_sentence, endpoint)} /></div> : null}
    {page.health === "slow" ? <div className="oc-hub-fix"><small>对它说：</small><Sentence sentence={page.fix_sentence} /></div> : null}
    {page.health === "absent" ? <div className="oc-hub-fix"><small>常见原因：它那边的定时没在运行，或它所在的电脑关了。对它说：</small>
      <Sentence sentence={page.fix_sentence} /></div> : null}
    {page.health === "paused" ? <div><button type="button" data-variant="primary" disabled={busy} onClick={onResume}>恢复值守</button></div> : null}
  </>;
}

/** 自动化 › 中控: who keeps watch for the person. */
export function RouterSurface({ navigation, onNavigate }: {
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const overview = useQuery(hubQueries.overview());
  // The connect address is read after the router's own state.
  const setupReady = useAfterPrimary(!overview.isPending);
  const setup = useQuery({ ...agentQueries.setupInstruction(), enabled: setupReady });
  const [changing, setChanging] = useState(false);
  const [removing, setRemoving] = useState(false);
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all]);
  const pick = useMutation({
    mutationFn: (candidate: RouterCandidate) => hubApi.setSeat({ client_id: candidate.client_id, label: candidate.label, agent: candidate.agent }),
    onSuccess: async () => { setChanging(false); await refresh(); },
  });
  const setState = useMutation({ mutationFn: (state: "on" | "paused") => hubApi.setSeatState(state), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => hubApi.removeSeat(), onSuccess: async () => { setRemoving(false); await refresh(); } });
  if (overview.isPending) return <section className="oc-m6-today-state">{navigation}<Skeleton variant="page" label="正在读取中控" /></section>;
  if (overview.isError && overview.data === undefined) return <section className="oc-m6-today-state" role="alert"><h1>中控暂时读取不到</h1><p>{overview.error instanceof Error ? overview.error.message : "连接失败"}</p><button type="button" onClick={() => void overview.refetch()}>重新读取</button></section>;
  const page = overview.data;
  const seat = page.seat;
  const endpoint = setup.data?.mcpUrl;
  const busy = pick.isPending || setState.isPending || remove.isPending;
  const link = (href: string, text: ReactNode) => <a href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{text}</a>;
  const definition = page.definition;
  return <F10SettingsAdmission label="中控" state="normal" route={{ canonicalHref: ROUTER_HREF, restorationKey: "hub-router-title" }}
    identity={<IdentityBand title="中控" meta={<span>{healthLabel[page.health]}</span>} />}
    tertiaryNavigation={navigation}
    primary={<main className="oc-hub-router" id="hub-router-title" tabIndex={-1}>
      {!seat ? <section className="oc-hub-setup" aria-label="设一个中控">
        <p>让你自己的一个常驻 Agent 替你盯着 OC：它读每件进来的事，挑要紧的告诉你，把活派出去。没有中控也不影响使用，所有事会直接到你这里。</p>
        <Connect page={page} endpoint={endpoint} />
        <Candidates candidates={page.candidates} busy={busy} onPick={(candidate) => pick.mutate(candidate)} />
      </section> : <section className="oc-hub-status" data-health={page.health} aria-live="polite">
        <Status page={page} endpoint={endpoint} busy={busy} onResume={() => setState.mutate("on")} />
        <div className="oc-hub-status__row">
          <dl>
            <div><dt>等你</dt><dd>{link(messagesHref({ f: "you" }), page.counts.you)}</dd></div>
            <div><dt>等中控</dt><dd>{link(messagesHref({ f: "router" }), page.counts.router)}</dd></div>
            <div><dt>在做</dt><dd>{link(runningHref(), page.counts.work)}</dd></div>
          </dl>
          <div className="oc-hub-seat-actions">
            {seat.state !== "paused" ? <button type="button" disabled={busy} onClick={() => setState.mutate("paused")}>暂停值守</button> : null}
            <Menu label="更多" trigger={<button type="button" disabled={busy}>更多 ▾</button>} items={[
              { id: "change", label: "换一个中控", onSelect: () => { setChanging(true); setRemoving(false); } },
              { id: "remove", label: "取消中控", onSelect: () => { setRemoving(true); setChanging(false); } },
            ]} />
          </div>
        </div>
        {removing ? <div className="oc-hub-confirm-row" role="alert">
          <p>取消后 {seat.label} 变回普通连接，所有事直接到你这里。</p>
          <button type="button" data-variant="danger" disabled={busy} onClick={() => remove.mutate()}>确认取消中控</button>
          <button type="button" data-variant="quiet" onClick={() => setRemoving(false)}>算了</button>
        </div> : null}
        {changing ? <div className="oc-hub-change">
          <Candidates candidates={page.candidates} busy={busy} onPick={(candidate) => pick.mutate(candidate)} />
          <Connect page={page} endpoint={endpoint} />
          <button type="button" data-variant="quiet" onClick={() => setChanging(false)}>不换了</button>
        </div> : null}
      </section>}
      {pick.isError || setState.isError || remove.isError ? <p role="alert">没有保存成功，请再试一次。</p> : null}
      <details className="oc-hub-fold">
        <summary>说明书（你写给它的话） · {definition.version ? `第 ${definition.version} 版 · ${instantLabel(definition.saved_at)}` : "还没改过"}</summary>
        <Definition overview={page} />
      </details>
      <details className="oc-hub-fold">
        <summary>它最近做了什么</summary>
        {page.recent.length ? <ol className="oc-hub-decisions">{page.recent.map((decision) => <li key={decision.decision_id}>
          <p>{decisionSentence(decision)}</p>
          {decision.quote ? <blockquote>{decision.quote}</blockquote> : null}
          <small>{instantLabel(decision.created_at)}</small>
        </li>)}</ol> : <p>还没有处理记录。</p>}
      </details>
    </main>}
    detail={null}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "说明书", value: definition.version ? `第 ${definition.version} 版` : "默认" }]} />} />;
}

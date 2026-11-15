import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type {
  AutomationOverview, Autonomy, DefinitionDraft, Handling, MessageType, RouterCandidate,
} from "@oc/contract/automation";
import { F10SettingsAdmission } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { hubApi, hubQueries, instantLabel, invalidateAfterReceipt, queryKeys } from "@/query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { getPlatformBridge } from "@/platform/runtime";
import { agoLabel, autonomyLabel, handlingLabel, healthLabel } from "./hub-labels";
import { messagesHref } from "./messages-surface";
import { runningHref } from "./running-surface";
import "./hub-surface.css";

const ROUTER_HREF = "/cockpit?v=automation";
const CONNECT_HREF = "/cockpit?v=agent";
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

function Candidates({ candidates, busy, onPick, onNavigate }: {
  readonly candidates: readonly RouterCandidate[];
  readonly busy: boolean;
  readonly onPick: (candidate: RouterCandidate) => void;
  readonly onNavigate: (href: string) => void;
}) {
  if (!candidates.length) return <p>还没有接入任何 Agent。<a href={CONNECT_HREF} onClick={(event) => { event.preventDefault(); onNavigate(CONNECT_HREF); }}>去接入一个 →</a></p>;
  return <ul className="oc-hub-candidates">{candidates.map((candidate) => <li key={candidate.client_id}>
    <div><strong>{candidate.label}</strong><small>{candidate.agent ? `${candidate.agent} · ` : ""}{candidate.last_seen_at ? `最近来过：${agoLabel(candidate.last_seen_at)}` : "还没有来过"}</small></div>
    {candidate.is_router ? <span className="oc-status" data-tone="trace">现在的中控</span>
      : <button type="button" disabled={busy} onClick={() => onPick(candidate)}>设为中控</button>}
  </li>)}</ul>;
}

function Sentence({ sentence }: { readonly sentence: string }) {
  const [copied, setCopied] = useState(false);
  return <div className="oc-hub-sentence"><code>{sentence}</code>
    <button type="button" onClick={() => void getPlatformBridge().copyText(sentence).then(() => setCopied(true)).catch(() => undefined)}>{copied ? "已复制" : "复制"}</button></div>;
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
    <header><h2 id="hub-definition-title">说明书</h2>
      <small>{version ? `第 ${version} 版 · ${instantLabel(overview.definition.saved_at)}保存` : "还没改过，用的是默认内容"}</small></header>
    <p>中控每次值守都先读这里。写给它看的话，用平常的句子就行。</p>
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

/** 自动化 › 中控: name the one resident Agent that keeps watch, and tell it how. */
export function RouterSurface({ navigation, onNavigate }: {
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const overview = useQuery(hubQueries.overview());
  const [changing, setChanging] = useState(false);
  const [removing, setRemoving] = useState(false);
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all]);
  const pick = useMutation({
    mutationFn: (candidate: RouterCandidate) => hubApi.setSeat({ client_id: candidate.client_id, label: candidate.label, agent: candidate.agent }),
    onSuccess: async () => { setChanging(false); await refresh(); },
  });
  const setState = useMutation({ mutationFn: (state: "on" | "paused") => hubApi.setSeatState(state), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => hubApi.removeSeat(), onSuccess: async () => { setRemoving(false); await refresh(); } });
  if (overview.isPending) return <section className="oc-m6-today-state" aria-busy="true"><h1>正在读取中控</h1></section>;
  if (overview.isError && overview.data === undefined) return <section className="oc-m6-today-state" role="alert"><h1>中控暂时读取不到</h1><p>{overview.error instanceof Error ? overview.error.message : "连接失败"}</p><button type="button" onClick={() => void overview.refetch()}>重新读取</button></section>;
  const page = overview.data;
  const seat = page.seat;
  const busy = pick.isPending || setState.isPending || remove.isPending;
  const link = (href: string, text: ReactNode) => <a href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{text}</a>;
  const status = !seat ? null
    : page.health === "on" ? `${seat.label} 正在值守 · ${agoLabel(seat.last_check_in_at)}来过`
      : page.health === "paused" ? `值守已暂停。现在所有事都直接通知你。`
        : page.health === "waiting" ? `已把 ${seat.label} 设为中控，它还没来过。对它说下面这句话，它就开始值守。`
          : `${seat.label} 已经 ${agoLabel(seat.last_check_in_at).replace("前", "")}没来了。这期间的事都直接通知你。`;
  return <F10SettingsAdmission label="中控" state="normal" route={{ canonicalHref: ROUTER_HREF, restorationKey: "hub-router-title" }}
    identity={<IdentityBand title="中控" meta={<span>{seat ? healthLabel[page.health] : "指定一个常驻 Agent 替你盯着所有事。你只和它聊。"}</span>} />}
    tertiaryNavigation={navigation}
    primary={<main className="oc-hub-router" id="hub-router-title" tabIndex={-1}>
      {!seat ? <section className="oc-hub-setup" aria-labelledby="hub-setup-title">
        <h2 id="hub-setup-title">三步设好中控</h2>
        <p>中控是你自己的一个常驻 Agent。OC 把进来的每件事交给它，它挑要紧的告诉你，并把活派给干活的 Agent。没有中控也不影响使用：所有事会直接通知你。</p>
        <ol>
          <li><strong>选一个常驻 Agent，设为中控</strong>
            <Candidates candidates={page.candidates} busy={busy} onPick={(candidate) => pick.mutate(candidate)} onNavigate={onNavigate} />
            <small>设为中控后，这个连接只能读消息、派活、转达你的回答和查看进度；它改不了你的项目和资料。</small></li>
          <li><strong>对它说这句话</strong><Sentence sentence={page.sentence} /></li>
          <li><strong>之后只和它聊</strong><p>想知道全貌时回到 OC：你的东西都在，每件事怎么处理的都有记录。</p></li>
        </ol>
      </section> : <>
        <section className="oc-hub-status" data-health={page.health} aria-live="polite">
          <p>{status}</p>
          {page.health !== "on" && page.health !== "paused" ? <Sentence sentence={page.sentence} /> : null}
          <dl>
            <div><dt>等你</dt><dd>{link(messagesHref({ f: "you" }), page.counts.you)}</dd></div>
            <div><dt>等中控</dt><dd>{link(messagesHref({ f: "router" }), page.counts.router)}</dd></div>
            <div><dt>执行中</dt><dd>{link(runningHref(), page.counts.work)}</dd></div>
          </dl>
          <div className="oc-hub-seat-actions">
            <button type="button" disabled={busy} onClick={() => setState.mutate(seat.state === "paused" ? "on" : "paused")}>{seat.state === "paused" ? "恢复值守" : "暂停值守"}</button>
            <button type="button" disabled={busy} onClick={() => setChanging((open) => !open)}>{changing ? "不换了" : "换一个中控"}</button>
            {removing ? <><button type="button" disabled={busy} onClick={() => remove.mutate()}>确认取消中控</button><button type="button" onClick={() => setRemoving(false)}>算了</button></>
              : <button type="button" disabled={busy} onClick={() => setRemoving(true)}>取消中控</button>}
          </div>
          {changing ? <Candidates candidates={page.candidates} busy={busy} onPick={(candidate) => pick.mutate(candidate)} onNavigate={onNavigate} /> : null}
        </section>
      </>}
      {pick.isError || setState.isError || remove.isError ? <p role="alert">没有保存成功，请再试一次。</p> : null}
      <Definition overview={page} />
    </main>}
    detail={null}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "说明书", value: page.definition.version ? `第 ${page.definition.version} 版` : "默认" }]} />} />;
}

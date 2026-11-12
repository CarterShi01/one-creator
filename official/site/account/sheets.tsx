import { useEffect, useRef, useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { HomeCatalogView, HomeComponentId, HomeInstanceView } from "@oc/contract/home";
import { homeApi, homeQueries } from "./api";
import { componentCopy } from "./copy";
import { useT } from "./i18n";

function Sheet({ titleId, busy, onClose, children }: {
  readonly titleId: string;
  readonly busy: boolean;
  readonly onClose: () => void;
  readonly children: ReactNode;
}) {
  const { t } = useT();
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => { if (dialog?.open) dialog.close(); };
  }, []);
  return <dialog ref={dialogRef} className="sheet" aria-labelledby={titleId} onCancel={(event) => {
    event.preventDefault();
    if (!busy) onClose();
  }} onMouseDown={(event) => {
    if (event.target === event.currentTarget && !busy) onClose();
  }}>
    <div className="sheet-body">
      <button className="sheet-close" type="button" onClick={onClose} disabled={busy} aria-label={t("Close", "关闭")}>×</button>
      {children}
    </div>
  </dialog>;
}

function price(amountMinor: number, currency: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency", currency: currency.toUpperCase(), minimumFractionDigits: 0,
  }).format(amountMinor / 100);
}

/** Turn on Personal Pro for one OC. During the preview nothing is charged. */
export function UpgradeSheet({ instance, catalogVersion, plan, onClose }: {
  readonly instance: HomeInstanceView;
  readonly catalogVersion: number;
  readonly plan: HomeCatalogView["plans"][number];
  readonly onClose: () => void;
}) {
  const { t } = useT();
  const queryClient = useQueryClient();
  const [phase, setPhase] = useState<"offer" | "activating" | "ready">("offer");
  const turnOn = useMutation({
    mutationFn: async () => {
      const checkout = await homeApi.createCheckout({
        instanceId: instance.id,
        targetPlanId: plan.id,
        catalogVersion,
        idempotencyKey: crypto.randomUUID(),
        returnTo: "/account",
      });
      try {
        return await homeApi.completePreviewCheckout(checkout.id);
      } catch (error) {
        await homeApi.cancelCheckout(checkout.id).catch(() => undefined);
        throw error;
      }
    },
    onSuccess: async (result) => {
      if (result.status !== "completed") return;
      await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
      setPhase("activating");
    },
  });
  useEffect(() => {
    if (phase !== "activating") return;
    let active = true;
    let timer = 0;
    const poll = async () => {
      try {
        const result = await queryClient.fetchQuery({ ...homeQueries.current(), staleTime: 0 });
        const current = result.kind === "ready"
          ? result.home.instances.find((candidate) => candidate.id === instance.id) : undefined;
        if (current?.activation_status === "ready") {
          if (active) setPhase("ready");
          return;
        }
      } catch { /* the OC can still finish while the account service reconnects */ }
      if (active) timer = window.setTimeout(poll, 2_000);
    };
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [phase, instance.id, queryClient]);
  const billing = plan.billing;
  if (!billing) return null;
  const failed = turnOn.isError || (turnOn.data !== undefined && turnOn.data.status !== "completed");

  return <Sheet titleId="upgrade-title" busy={turnOn.isPending} onClose={onClose}>
    {phase === "ready" ? <div className="sheet-result" role="status">
      <span className="sheet-check" aria-hidden="true">✓</span>
      <h2 id="upgrade-title">{t("Personal Pro is on", "Personal Pro 已开通")}</h2>
      <p>{t(`${instance.name} now has Personal Pro. Nothing was charged.`, `${instance.name} 已开通 Personal Pro，没有产生任何费用。`)}</p>
      <div className="sheet-actions"><button className="btn btn-primary" type="button" onClick={onClose}>{t("Done", "完成")}</button></div>
    </div> : phase === "activating" ? <div className="sheet-result" role="status">
      <h2 id="upgrade-title">{t("Turning on Personal Pro…", "正在开通 Personal Pro…")}</h2>
      <p>{t(`Waiting for ${instance.name} to pick it up. This usually takes less than a minute, and you can keep working meanwhile.`,
        `正在等待 ${instance.name} 生效，通常不到一分钟，期间可以照常使用。`)}</p>
      <div className="sheet-actions"><button className="btn btn-ghost" type="button" onClick={onClose}>{t("Close", "关闭")}</button></div>
    </div> : <>
      <span className="tag">{t("Preview: no charge", "预览期：不收费")}</span>
      <h2 id="upgrade-title">Personal Pro</h2>
      <p>{t("OC on your own server, and Autopilot so agents can finish tasks while you are away.", "把 OC 装在你自己的服务器上，以及自动驾驶：你不在时，Agent 也能把任务做完。")}</p>
      <dl className="sheet-facts">
        <div><dt>{t("For", "开通对象")}</dt><dd>{instance.name}</dd></div>
        <div><dt>{t("Today", "现在")}</dt><dd>{t("Free during the preview", "预览期间免费")}</dd></div>
        <div><dt>{t("After the preview", "预览结束后")}</dt><dd>{t(`${price(billing.amount_minor, billing.currency)} a month`, `每月 ${price(billing.amount_minor, billing.currency)}`)}</dd></div>
      </dl>
      {failed ? <p className="notice notice-bad" role="alert">{t("That did not work. Nothing was charged. Please try again.", "没有成功，也没有产生费用。请再试一次。")}</p> : null}
      <div className="sheet-actions">
        <button className="btn btn-ghost" type="button" onClick={onClose} disabled={turnOn.isPending}>{t("Not now", "暂不需要")}</button>
        <button className="btn btn-primary" type="button" onClick={() => turnOn.mutate()} disabled={turnOn.isPending}>
          {turnOn.isPending ? t("Turning on…", "正在开通…") : t("Turn on Personal Pro", "开通 Personal Pro")}
        </button>
      </div>
      <p className="fine">{t("We do not ask for a card during the preview, and your work never leaves your OC.", "预览期间不需要绑定银行卡，你的工作内容也不会离开你的 OC。")}</p>
    </>}
  </Sheet>;
}

/** Choose which parts of OC appear in its menu. Hiding a part never deletes anything. */
export function ComponentsSheet({ instance, catalog, onClose }: {
  readonly instance: HomeInstanceView;
  readonly catalog: HomeCatalogView;
  readonly onClose: () => void;
}) {
  const { t } = useT();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<ReadonlySet<HomeComponentId>>(() => new Set(instance.enabled_components));
  const update = useMutation({
    mutationFn: () => homeApi.updateComponents({
      instanceId: instance.id,
      expectedRevision: instance.components_revision,
      enabledComponents: catalog.components.map((component) => component.id).filter((component) => selected.has(component)),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
      onClose();
    },
    onError: async (error) => {
      if ("status" in error && error.status === 409) {
        await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
      }
    },
  });
  const toggle = (component: HomeComponentId, checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(component); else next.delete(component);
      return next;
    });
  };
  const conflict = update.error && "status" in update.error && update.error.status === 409;
  return <Sheet titleId="components-title" busy={update.isPending} onClose={onClose}>
    <h2 id="components-title">{t("What this OC shows", "显示哪些功能")}</h2>
    <p>{t(`Choose the parts you use in ${instance.name}. Hiding one never deletes anything.`, `选择你在 ${instance.name} 里要用的功能。隐藏不会删除任何内容。`)}</p>
    <fieldset className="choices">
      <legend>{t("Features", "功能")}</legend>
      {catalog.components.map((component) => {
        const copy = componentCopy[component.id];
        return <label key={component.id}>
          <input type="checkbox" checked={selected.has(component.id)} disabled={component.required || update.isPending}
            onChange={(event) => toggle(component.id, event.currentTarget.checked)} />
          <span><strong>{copy ? t(...copy.name) : component.name}</strong><small>{copy ? t(...copy.about) : component.promise}</small></span>
          {component.required ? <em>{t("Always on", "始终开启")}</em> : null}
        </label>;
      })}
    </fieldset>
    {update.error ? <p className="notice notice-bad" role="alert">{conflict
      ? t("These settings were changed somewhere else. Close this and open it again to see the latest.", "这些设置已在别处被修改。请关闭后重新打开查看最新内容。")
      : t("Could not save. Please try again.", "保存失败，请再试一次。")}</p> : null}
    <div className="sheet-actions">
      <button className="btn btn-ghost" type="button" onClick={onClose} disabled={update.isPending}>{t("Cancel", "取消")}</button>
      {conflict ? null : <button className="btn btn-primary" type="button" onClick={() => update.mutate()} disabled={update.isPending}>
        {update.isPending ? t("Saving…", "正在保存…") : t("Save", "保存")}
      </button>}
    </div>
  </Sheet>;
}

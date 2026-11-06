import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  HomeCatalogView,
  HomeCheckoutView,
  HomeComponentId,
  HomeInstallOptionView,
  HomeInstanceView,
  HomePlacement,
  HomeView,
} from "@oc/contract/home";
import { admissionApi, homeApi, homeQueries } from "@/query";
import { ACCOUNT_HOME_PATH, PRODUCT_NAME, PRODUCT_PROMISE } from "@/platform/product-entry";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { BrandMark } from "@/ui/primitives";

const placementCopy: Readonly<Record<HomePlacement, {
  readonly ordinal: string;
  readonly title: string;
  readonly description: string;
  readonly note: string;
  readonly badge: string;
  readonly bestFor: string;
}>> = {
  local: {
    ordinal: "01",
    title: "This computer",
    description: "Try ContextOctopus privately on the computer you use today.",
    note: "Docker Desktop or Docker Engine",
    badge: "Easiest to try",
    bestFor: "Personal use · local Agents",
  },
  recommended_cloud: {
    ordinal: "02",
    title: "New cloud server",
    description: "Run the same OC on a supported server. Resident Agents can keep working when your laptop is closed.",
    note: "You own the cloud account and bill",
    badge: "Always on",
    bestFor: "Remote access · persistent Agents",
  },
  existing_server: {
    ordinal: "03",
    title: "Existing server",
    description: "Add ContextOctopus to a Linux server you already control.",
    note: "Linux host with Docker",
    badge: "Use what you have",
    bestFor: "Existing VPS · Agent server",
  },
};

const workspaceStatusCopy: Readonly<Record<HomeInstanceView["status"], {
  readonly action: string;
  readonly compactAction: string;
  readonly heading: string;
  readonly signal: string;
  readonly note: string;
  readonly summary: string;
}>> = {
  preparing: {
    action: "Continue setup",
    compactAction: "Continue",
    heading: "Finish setting up your Workspace.",
    signal: "Preparing",
    note: "Installation has started",
    summary: "Return to the private machine and finish the verified installation steps.",
  },
  waiting_for_claim: {
    action: "Continue setup",
    compactAction: "Continue",
    heading: "Link your private Workspace.",
    signal: "Waiting for claim",
    note: "Confirm ownership to finish",
    summary: "The private machine is waiting for this Account to confirm ownership.",
  },
  ready: {
    action: "Open Workspace",
    compactAction: "Open",
    heading: PRODUCT_PROMISE,
    signal: "Ready",
    note: "Healthy",
    summary: "This OC is linked to your account. Projects and Agent history stay in its private Workspace.",
  },
  offline: {
    action: "Try Workspace",
    compactAction: "Try",
    heading: "Your Workspace may still be reachable.",
    signal: "Offline",
    note: "No recent health signal",
    summary: "No recent health signal. This does not mean your private working data is lost.",
  },
  needs_attention: {
    action: "Review Workspace",
    compactAction: "Review",
    heading: "Your Workspace needs attention.",
    signal: "Needs attention",
    note: "Open the private recovery surface",
    summary: "Open the private Workspace to review the issue. Working data stays private.",
  },
};

function ProductHeader({ home }: {
  readonly home: HomeView;
}) {
  const primary = home.instances.find((instance) => instance.id === home.primary_instance_id)
    ?? home.instances[0] ?? null;
  return <header className="co-home-header">
    <a className="co-home-brand" href={ACCOUNT_HOME_PATH} aria-label={`${PRODUCT_NAME} Account settings`} title="Account settings">
      <BrandMark />
      <span><strong>{PRODUCT_NAME}</strong><small>Account</small></span>
    </a>
    <p className="co-home-promise">{PRODUCT_PROMISE}</p>
    {primary ? <a className="co-home-workspace-link" href={`/api/home/cockpits/${encodeURIComponent(primary.id)}/open`} title="Open your private work surface">Workspace</a> : null}
    <AccountMenu
      email={home.account.email}
      onLogout={() => admissionApi.logout()}
    />
  </header>;
}

function CustodyStrip() {
  return <aside className="co-custody-strip" aria-label="Data custody boundary">
    <span>PRIVATE BY DESIGN</span>
    <div>
      <strong>Account settings know the connection</strong>
      <p>Identity, linked OC installations, plan, and enabled components.</p>
    </div>
    <i aria-hidden="true">→</i>
    <div>
      <strong>Workspace keeps the work</strong>
      <p>Projects, tasks, experts, and Agent history.</p>
    </div>
    <em>Your working data stays on your machine.</em>
  </aside>;
}

function OfficialAdmission({ serverLoginUrl }: { readonly serverLoginUrl: string | null }) {
  const nativeSurface = new URLSearchParams(window.location.search).get("surface") === "desktop";
  const entry = useMemo(() => {
    const current = new URL(window.location.href);
    const error = current.searchParams.get("auth_error");
    current.searchParams.delete("auth_error");
    current.hash = "";
    return {
      error,
      loginUrl: serverLoginUrl === null
        ? null
        : `/api/auth/start?return_to=${encodeURIComponent(`${current.pathname}${current.search}${current.hash}`)}`,
    };
  }, [serverLoginUrl]);
  const copy = entry.error === "cancelled"
    ? {
        title: "Sign-in was cancelled.",
        detail: "Nothing changed. Continue when you are ready.",
      }
    : entry.error === "sign_in_expired"
      ? {
          title: "That sign-in attempt expired.",
          detail: "Start a fresh secure sign-in to continue.",
        }
      : {
          title: "Sign-in did not finish.",
          detail: "Nothing changed. Please try again.",
        };
  return <main className="co-home-admission">
    <section>
      <span>CONTEXTOCTOPUS / ACCOUNT</span>
      <BrandMark className="co-home-admission__mark" />
      <h1>{entry.error ? copy.title : nativeSurface ? "Sign in from your OC app." : "Your account. Your OC."}</h1>
      <p>{nativeSurface ? "Return to the app to sign in securely in your system browser. Your private Workspace remains independent of this account session." : "Use Google or your email to sign in or create an account. Download and open OC first; sign in when you need to connect your account."}</p>
      {entry.error ? <p className="co-home-admission__error" role="alert">{copy.detail}</p> : !entry.loginUrl && !nativeSurface ? <p role="alert">The official identity provider is not configured.</p> : null}
      {nativeSurface ? <a href="contextoctopus://account">Return to OC app</a> : entry.loginUrl ? <a href={entry.loginUrl}>Continue securely</a> : null}
      <a href="/#downloads">Download OC</a>
    </section>
  </main>;
}

function ClaimReview({ home, code, onFinished }: {
  readonly home: HomeView;
  readonly code: string;
  readonly onFinished: () => void;
}) {
  const queryClient = useQueryClient();
  const preview = useQuery({
    queryKey: ["home", "claim-preview", code],
    queryFn: () => homeApi.previewClaim(code),
    retry: false,
  });
  const accept = useMutation({
    mutationFn: () => homeApi.acceptClaim(code),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
      onFinished();
    },
  });
  const placement = preview.data ? placementCopy[preview.data.placement] : null;
  return <div className="co-home-frame">
    <ProductHeader home={home} />
    <main className="co-claim-main">
      <SetupProgress current={3} />
      <section className="co-claim-review" aria-labelledby="claim-title">
        <div className="co-claim-review__copy">
          <span>FINAL STEP</span>
          <h1 id="claim-title">Connect this Workspace.</h1>
          <p>Review the machine you just installed. Connecting shares identity, plan, and health status—not your working data.</p>
        </div>
        {preview.isPending ? <div className="co-claim-status" role="status"><strong>Checking proof of possession…</strong><p>Verifying the one-time code and Workspace key.</p></div>
          : preview.isError ? <div className="co-claim-status" role="alert"><strong>This claim is not available.</strong><p>{preview.error.message}</p><button type="button" onClick={onFinished}>Return to Account</button></div>
            : <div className="co-claim-confirm">
              <span>REVIEW BEFORE CONNECTING</span>
              <dl>
                <div><dt>Workspace</dt><dd>{preview.data.instance_name}<small>{preview.data.instance_id}</small></dd></div>
                <div><dt>Placement</dt><dd>{placement?.title}<small>{placement?.note}</small></dd></div>
                <div><dt>Version</dt><dd>{preview.data.version ?? "Not reported"}<small>Private runtime release</small></dd></div>
                <div><dt>Key fingerprint</dt><dd className="co-claim-fingerprint">{preview.data.key_fingerprint.slice(0, 16)}…<small>Compare with the installer if prompted</small></dd></div>
              </dl>
              {accept.error ? <p className="co-upgrade-error" role="alert">{accept.error.message}</p> : null}
              <footer>
                <button type="button" onClick={onFinished}>Not this Workspace</button>
                <button className="co-home-primary-action" type="button" onClick={() => accept.mutate()} disabled={accept.isPending}>
                  {accept.isPending ? "Connecting…" : "Connect Workspace"} <span aria-hidden="true">→</span>
                </button>
              </footer>
              <p className="co-claim-expiry">One-time claim · expires {new Date(preview.data.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</p>
            </div>}
      </section>
      <CustodyStrip />
    </main>
  </div>;
}

function pendingClaimCode(): string | null {
  const parameters = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const fromHash = parameters.get("claim");
  try {
    if (fromHash) {
      sessionStorage.setItem("contextoctopus.pendingClaim", fromHash);
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
      return fromHash;
    }
    return sessionStorage.getItem("contextoctopus.pendingClaim");
  } catch {
    if (fromHash) window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
    return fromHash;
  }
}

function placementFromLocation(): HomePlacement | null {
  const value = new URLSearchParams(window.location.search).get("placement");
  return value === "local" || value === "recommended_cloud" || value === "existing_server" ? value : null;
}

function PlacementDecision({ onBack }: { readonly onBack?: (() => void) | undefined }) {
  const offers = useQuery(homeQueries.installOptions());
  const [selected, setSelected] = useState<HomePlacement | null>(placementFromLocation);
  const option = offers.data?.options.find((candidate) => candidate.placement === selected) ?? null;
  useEffect(() => {
    const reflectLocation = () => setSelected(placementFromLocation());
    window.addEventListener("popstate", reflectLocation);
    return () => window.removeEventListener("popstate", reflectLocation);
  }, []);
  const choose = (placement: HomePlacement) => {
    const target = new URL(window.location.href);
    target.searchParams.set("advanced", "server");
    target.searchParams.set("placement", placement);
    window.history.pushState({ contextOctopusSetup: placement }, "", `${target.pathname}${target.search}`);
    setSelected(placement);
  };
  const backToMethods = () => {
    const target = new URL(window.location.href);
    target.searchParams.delete("placement");
    window.history.pushState({ contextOctopusSetup: "placement" }, "", `${target.pathname}${target.search}`);
    setSelected(null);
  };
  if (selected && option) return <InstallationGuide option={option} onBack={backToMethods} />;

  return <section className="co-home-onboarding" aria-labelledby="placement-title">
    <SetupProgress current={1} />
    <header className="co-home-onboarding__intro">
      <div>
        <span>SET UP YOUR WORKSPACE</span>
        <h1 id="placement-title">Advanced server installation.</h1>
      </div>
      <p>Your Workspace stores the actual work. Pick a location you control—you can add another one later.</p>
    </header>
    <div className="co-placement-grid">
      {(["recommended_cloud", "existing_server"] as const).map((placement) => {
        const copy = placementCopy[placement];
        const offer = offers.data?.options.find((candidate) => candidate.placement === placement);
        return <article key={placement} className="co-placement-card">
          <div className="co-placement-card__icon" data-placement={placement} aria-hidden="true"><i /><i /><i /></div>
          <span>{copy.badge}</span>
          <h2>{copy.title}</h2>
          <p>{copy.description}</p>
          <dl><div><dt>Best for</dt><dd>{copy.bestFor}</dd></div><div><dt>Requires</dt><dd>{copy.note}</dd></div></dl>
          <button type="button" onClick={() => choose(placement)} disabled={offers.isPending || offer?.status === "unavailable"}>
            {offers.isPending ? "Checking availability…" : offer?.status === "unavailable" ? "Coming soon" : `Choose ${copy.title}`} <span aria-hidden="true">→</span>
          </button>
        </article>;
      })}
    </div>
    {onBack ? <button className="co-placement-back" type="button" onClick={onBack}>Back to Your Workspace</button> : null}
    <p className="co-home-decision__gate" role="status"><strong>For a personal computer, install the OC app.</strong> These existing unattended server installers are an advanced option, not a second product.</p>
    {offers.isError ? <p className="co-upgrade-error" role="alert">Installation options could not be reached. Check your connection and try again.</p> : null}
  </section>;
}

function SetupProgress({ current }: { readonly current: 1 | 2 | 3 }) {
  const steps = ["Choose location", "Install Workspace", "Connect account"] as const;
  return <ol className="co-setup-progress" aria-label="Workspace setup progress">
    {steps.map((step, index) => <li key={step} data-current={current === index + 1} data-complete={current > index + 1}>
      <span>{current > index + 1 ? "✓" : index + 1}</span><strong>{step}</strong>
    </li>)}
  </ol>;
}

function InstallationGuide({ option, onBack }: {
  readonly option: HomeInstallOptionView;
  readonly onBack: () => void;
}) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const copy = placementCopy[option.placement];
  const copyCommand = async () => {
    if (!option.command) return;
    try {
      await navigator.clipboard.writeText(option.command);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  };
  return <section className="co-installation-page" aria-labelledby="installation-title">
    <SetupProgress current={2} />
    <button className="co-installation-back" type="button" onClick={onBack}>← Change location</button>
    <header className="co-installation-heading">
      <div><span>INSTALL ON {copy.title.toUpperCase()}</span><h1 id="installation-title">Install your private Workspace.</h1></div>
      <p>Run one verified installer. It will check Docker, storage, health, backup, and recovery before it asks you to connect this account.</p>
    </header>
    <div className="co-installation-layout">
      <section className="co-installation-runbook" aria-label="Installation steps">
        <span>{option.status === "available" ? `SIGNED RELEASE ${option.release_version}` : "PUBLICATION STATUS"}</span>
      {option.status === "unavailable" ? <div className="co-installation-unavailable" role="status">
        <strong>Installation is not open yet.</strong>
        <p>{option.reason}</p>
      </div> : <>
        <ol className="co-installation-steps">
          <li><span>1</span><div><strong>{option.delivery === "provider_marketplace" ? "Open your cloud provider" : "Run the installer"}</strong><p>{option.delivery === "provider_marketplace" ? "Choose the server size and region in your provider account." : "Copy the command to the machine you chose and run it in a terminal."}</p></div></li>
          <li><span>2</span><div><strong>Keep this page open</strong><p>The installer checks the private runtime and prints a secure connection link.</p></div></li>
          <li><span>3</span><div><strong>Connect your account</strong><p>Open that link, review the machine, and confirm once. Then Workspace is ready.</p></div></li>
        </ol>
      </>}
      </section>
      <aside className="co-installation-action">
        <span>START INSTALLATION</span>
        <h2>{copy.title}</h2>
        <p>{copy.note}</p>
        {option.command ? <pre className="co-installation-command"><code>{option.command}</code></pre> : null}
        {option.status === "available" && option.command ? <button className="co-installation-primary" type="button" onClick={() => void copyCommand()}>{copyState === "copied" ? "Copied—run it in your terminal" : "Copy install command"}</button> : null}
        {option.status === "available" && option.action_url ? <a className="co-installation-primary" href={option.action_url} rel="noreferrer">Open cloud provider <span aria-hidden="true">↗</span></a> : null}
        <p className="co-installation-feedback" aria-live="polite">{copyState === "copied" ? "Command copied. Return here from the secure link shown by the installer." : copyState === "failed" ? "Copy was blocked. Select the command above and copy it manually." : "No cloud password, provider token, or working data passes through Account settings."}</p>
      </aside>
    </div>
  </section>;
}

function planName(catalog: HomeCatalogView | undefined, id: HomeInstanceView["plan_id"]): string {
  return catalog?.plans.find((plan) => plan.id === id)?.name ?? id;
}

function planState(instance: HomeInstanceView): string {
  if (instance.plan_id === "free") return "Included with this Workspace";
  if (instance.plan_id === "enterprise" && instance.activation_status === "free") {
    return "Managed by your organization";
  }
  if (instance.activation_status === "ready") return "Active on this Workspace";
  if (instance.activation_status === "activating") return "Activation in progress";
  if (instance.activation_status === "needs_attention") return "Activation needs attention";
  return "Entitlement pending";
}

function price(amountMinor: number, currency: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency", currency: currency.toUpperCase(), minimumFractionDigits: 0,
  }).format(amountMinor / 100);
}

function UpgradeSheet({ instance, catalogVersion, plan, onClose }: {
  readonly instance: HomeInstanceView;
  readonly catalogVersion: number;
  readonly plan: NonNullable<HomeCatalogView["plans"][number]>;
  readonly onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [checkout, setCheckout] = useState<HomeCheckoutView | null>(null);
  const [activationPhase, setActivationPhase] = useState<"checkout" | "activating" | "ready">("checkout");
  const create = useMutation({
    mutationFn: () => homeApi.createCheckout({
      instanceId: instance.id,
      targetPlanId: plan.id,
      catalogVersion,
      idempotencyKey: crypto.randomUUID(),
      returnTo: ACCOUNT_HOME_PATH,
    }),
    onSuccess: setCheckout,
  });
  const complete = useMutation({
    mutationFn: () => homeApi.completePreviewCheckout(checkout!.id),
    onSuccess: async (result) => {
      setCheckout(result);
      if (result.status === "completed") {
        await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
        setActivationPhase("activating");
      }
    },
  });
  const cancel = useMutation({
    mutationFn: () => homeApi.cancelCheckout(checkout!.id),
    onSuccess: onClose,
  });
  const error = create.error ?? complete.error ?? cancel.error;
  const billing = plan.billing;
  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => { if (dialog?.open) dialog.close(); };
  }, []);
  useEffect(() => {
    if (activationPhase !== "activating") return;
    let active = true;
    let timer = 0;
    const poll = async () => {
      try {
        const result = await queryClient.fetchQuery({ ...homeQueries.current(), staleTime: 0 });
        const current = result.kind === "ready"
          ? result.home.instances.find((candidate) => candidate.id === instance.id) : undefined;
        if (current?.activation_status === "ready") {
          if (active) setActivationPhase("ready");
          return;
        }
      } catch { /* the private Instance may still complete while Home reconnects */ }
      if (active) timer = window.setTimeout(poll, 2_000);
    };
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [activationPhase, instance.id, queryClient]);
  if (!billing) return null;

  return <dialog ref={dialogRef} className="co-upgrade-backdrop" aria-labelledby="upgrade-title" onCancel={(event) => {
    if (create.isPending || complete.isPending) event.preventDefault();
    else onClose();
  }} onMouseDown={(event) => {
    if (event.target === event.currentTarget && !create.isPending && !complete.isPending) onClose();
  }}>
    <section className="co-upgrade-sheet">
      <header>
        <span>PREVIEW BILLING — NO CHARGE</span>
        <button autoFocus type="button" onClick={onClose} disabled={create.isPending || complete.isPending} aria-label="Close upgrade">×</button>
      </header>
      {activationPhase === "ready" ? <div className="co-upgrade-result" role="status">
        <strong aria-hidden="true">✓</strong>
        <h2 id="upgrade-title">Personal Pro is ready.</h2>
        <p>A signed activation is now bound to <b>{instance.name}</b>. No payment was taken.</p>
        <ol className="co-upgrade-progress" aria-label="Upgrade progress">
          <li data-complete="true">Purchased</li><li data-complete="true">Activated</li><li data-complete="true">Ready</li>
        </ol>
        <button className="co-upgrade-primary" type="button" onClick={onClose}>Return to Account</button>
      </div> : activationPhase === "activating" ? <div className="co-upgrade-result" role="status">
        <strong aria-hidden="true">↻</strong>
        <h2 id="upgrade-title">Personal Pro is purchased.</h2>
        <p>Waiting for <b>{instance.name}</b> to collect and verify its signed activation. Your private work stays available; this usually completes within a minute.</p>
        <ol className="co-upgrade-progress" aria-label="Upgrade progress">
          <li data-complete="true">Purchased</li><li data-current="true">Activating</li><li>Ready</li>
        </ol>
        <button className="co-upgrade-primary" type="button" onClick={onClose}>Return to Account</button>
      </div> : <>
        <div className="co-upgrade-copy">
          <span>{checkout ? "FINAL CONFIRMATION" : "ONE WORKSPACE · ONE PLAN"}</span>
          <h2 id="upgrade-title">Unlock deeper personal automation.</h2>
          <p>Personal Pro adds scheduling, evaluation, automated Expert Team generation, and room for more personal Agents.</p>
        </div>
        <dl className="co-upgrade-order">
          <div><dt>Workspace</dt><dd>{instance.name}<small>{instance.id}</small></dd></div>
          <div><dt>Plan</dt><dd>{plan.name}<small>Bound only to this Workspace</small></dd></div>
          <div><dt>Price after preview</dt><dd>{price(billing.amount_minor, billing.currency)} / month<small>Today: $0 · Preview mode</small></dd></div>
          <div><dt>Working data</dt><dd>Stays private<small>Billing never receives Projects, Work, or Expert content</small></dd></div>
        </dl>
        {checkout ? <ol className="co-upgrade-progress" aria-label="Upgrade progress">
          <li data-complete="true">Reviewed</li><li data-current="true">Confirm</li><li>Activate</li>
        </ol> : null}
        {error ? <p className="co-upgrade-error" role="alert">{error.message}</p> : null}
        <footer>
          {checkout ? <button type="button" onClick={() => cancel.mutate()} disabled={cancel.isPending || complete.isPending}>Cancel</button> : <button type="button" onClick={onClose}>Not now</button>}
          {checkout ? <button className="co-upgrade-primary" type="button" onClick={() => complete.mutate()} disabled={complete.isPending || cancel.isPending}>
            {complete.isPending ? "Activating…" : "Complete preview purchase"}
          </button> : <button className="co-upgrade-primary" type="button" onClick={() => create.mutate()} disabled={create.isPending}>
            {create.isPending ? "Preparing…" : "Continue with preview"}
          </button>}
        </footer>
        <small className="co-upgrade-disclaimer">Preview simulates checkout and signed activation for product testing. It does not collect a card or create a charge.</small>
      </>}
    </section>
  </dialog>;
}

function ComponentsSheet({ instance, catalog, onClose }: {
  readonly instance: HomeInstanceView;
  readonly catalog: HomeCatalogView;
  readonly onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState<ReadonlySet<HomeComponentId>>(
    () => new Set(instance.enabled_components),
  );
  const update = useMutation({
    mutationFn: () => homeApi.updateComponents({
      instanceId: instance.id,
      expectedRevision: instance.components_revision,
      enabledComponents: catalog.components
        .map((component) => component.id)
        .filter((component) => selected.has(component)),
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
  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => { if (dialog?.open) dialog.close(); };
  }, []);
  const toggle = (component: HomeComponentId, checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(component); else next.delete(component);
      return next;
    });
  };
  const conflict = update.error && "status" in update.error && update.error.status === 409;
  return <dialog ref={dialogRef} className="co-upgrade-backdrop" aria-labelledby="components-title" onCancel={(event) => {
    if (update.isPending) event.preventDefault(); else onClose();
  }} onMouseDown={(event) => {
    if (event.target === event.currentTarget && !update.isPending) onClose();
  }}>
    <section className="co-upgrade-sheet co-components-sheet">
      <header><span>WORKSPACE / COMPONENTS</span><button autoFocus type="button" onClick={onClose} disabled={update.isPending} aria-label="Close Component settings">×</button></header>
      <div className="co-upgrade-copy">
        <span>ONE PRIVATE WORKSPACE</span>
        <h2 id="components-title">Keep only what you use.</h2>
        <p>This changes navigation for <b>{instance.name}</b>. It never deletes Projects, Work, Expert Teams, or history.</p>
      </div>
      <fieldset className="co-component-options">
        <legend>Visible Components</legend>
        {catalog.components.map((component) => <label key={component.id}>
          <input
            type="checkbox"
            checked={selected.has(component.id)}
            disabled={component.required || update.isPending}
            onChange={(event) => toggle(component.id, event.currentTarget.checked)}
          />
          <span><strong>{component.name}</strong><small>{component.promise}</small></span>
          {component.required ? <em>Always on</em> : null}
        </label>)}
      </fieldset>
      {update.error ? <p className="co-upgrade-error" role="alert">{update.error.message}</p> : null}
      <p className="co-component-boundary"><strong>Plan and Components are separate.</strong> Your Plan controls capability depth; this selection only keeps the interface focused.</p>
      <footer>
        <button type="button" onClick={onClose} disabled={update.isPending}>Cancel</button>
        <button className="co-upgrade-primary" type="button" onClick={() => conflict ? onClose() : update.mutate()} disabled={update.isPending}>
          {update.isPending ? "Saving…" : conflict ? "Review latest settings" : "Save Component view"}
        </button>
      </footer>
    </section>
  </dialog>;
}

function InstallationSettings({ instance, catalog, billingEnabled = false }: {
  readonly instance: HomeInstanceView;
  readonly catalog: HomeCatalogView | undefined;
  readonly billingEnabled?: boolean;
}) {
  const [upgradeOpen, setUpgradeOpen] = useState(false);
  const [componentsOpen, setComponentsOpen] = useState(false);
  const components = instance.enabled_components.map((id) => (
    catalog?.components.find((component) => component.id === id)?.name ?? id
  ));
  const status = workspaceStatusCopy[instance.status];
  const cockpitEntry = `/api/home/cockpits/${encodeURIComponent(instance.id)}/open`;
  return <>
    <section className="co-account-installation" aria-labelledby="installation-name">
      <div>
        <span>SELECTED OC</span>
        <h2 id="installation-name">{instance.name}</h2>
        <p>{status.summary}</p>
        <div className="co-home-actions">
          <a className="co-home-primary-action" href={cockpitEntry}>{status.action} <span aria-hidden="true">→</span></a>
          <a href="contextoctopus://open">Open OC app</a>
        </div>
      </div>
      <aside className="co-console-signal" data-state={instance.status}>
        <span>WORKSPACE STATUS</span>
        <strong><i aria-hidden="true" />{status.signal}</strong>
        <p>{status.note}</p>
        <small>{instance.version ? `Version ${instance.version}` : "Version not reported"}</small>
      </aside>
    </section>
    <section className="co-console-settings" aria-label="Workspace settings">
      <article>
        <span>LOCATION</span><h2>{placementCopy[instance.placement].title}</h2>
        <p>{placementCopy[instance.placement].note}</p><small>{instance.id}</small>
      </article>
      <article>
        <span>PLAN</span><h2>{planName(catalog, instance.plan_id)}</h2>
        <p>{planState(instance)}</p>
        {billingEnabled && instance.plan_id === "free" && catalog?.plans.some((plan) => plan.id === "personal_pro" && plan.billing)
          ? <button type="button" onClick={() => setUpgradeOpen(true)}>Explore Personal Pro</button> : null}
      </article>
      <article>
        <span>COMPONENTS</span><h2>{components.length} enabled</h2>
        <p>{components.join(" · ")}</p><button type="button" onClick={() => setComponentsOpen(true)} disabled={!catalog}>Manage components</button>
      </article>
    </section>
    {upgradeOpen ? <UpgradeSheet
      instance={instance}
      catalogVersion={catalog!.version}
      plan={catalog!.plans.find((plan) => plan.id === "personal_pro")!}
      onClose={() => setUpgradeOpen(false)}
    /> : null}
    {componentsOpen && catalog ? <ComponentsSheet instance={instance} catalog={catalog} onClose={() => setComponentsOpen(false)} /> : null}
  </>;
}

function HomeBody({ home, catalog, catalogError, retryCatalog }: {
  readonly home: HomeView;
  readonly catalog: HomeCatalogView | undefined;
  readonly catalogError: Error | null;
  readonly retryCatalog: () => void;
}) {
  const primary = home.instances.find((instance) => instance.id === home.primary_instance_id)
    ?? home.instances[0] ?? null;
  const [selectedId, setSelectedId] = useState(primary?.id);
  const selected = home.instances.find((instance) => instance.id === selectedId) ?? primary;
  const advanced = new URLSearchParams(window.location.search).get("advanced") === "server";
  return <div className="co-home-frame">
    <a className="co-home-skip" href="#co-home-main">Skip to account settings</a>
    <ProductHeader home={home} />
    <main id="co-home-main">
      <header className="co-account-heading">
        <div><span>YOUR OC / YOUR ACCOUNT</span><h1>Account &amp; settings</h1>
          <p>One place for your identity, linked OC installations, and plan. Your work stays in Workspace.</p></div>
        <a href="contextoctopus://account">Open in OC app <span aria-hidden="true">↗</span></a>
      </header>
      {advanced ? <PlacementDecision onBack={() => window.location.assign(ACCOUNT_HOME_PATH)} /> : <div className="co-account-layout">
        <aside className="co-account-profile">
          <span>ACCOUNT</span>
          <h2>{home.account.display_name || home.account.email}</h2>
          <p>{home.account.email}</p>
          <hr />
          <span>YOUR OC INSTALLATIONS</span>
          {home.instances.length ? <ul aria-label="Your OC installations">{home.instances.map((instance) => <li key={instance.id}>
            <button type="button" aria-pressed={selected?.id === instance.id} onClick={() => setSelectedId(instance.id)}>
              <strong>{instance.name}</strong><small>{workspaceStatusCopy[instance.status].signal} · {planName(catalog, instance.plan_id)}</small>
            </button>
          </li>)}</ul> : <p>No OC linked yet. Start in the app, then confirm ownership here when prompted.</p>}
          <a href="/#downloads">Download OC</a>
          <p className="co-account-boundary">Each entry is a separate OC, not another machine in the same network. Signing in does not connect machines or grant Agent execution.</p>
        </aside>
        <section className="co-account-content" aria-label="OC settings">
          {catalogError ? <div className="co-account-notice" role="alert">
            <strong>Plan and component settings could not be loaded.</strong>
            <p>{catalogError.message} Your private Workspace is not affected.</p>
            <button type="button" onClick={retryCatalog}>Retry settings</button>
          </div> : null}
          {selected ? <InstallationSettings key={selected.id} instance={selected} catalog={catalog} billingEnabled={home.billing_mode === "preview"} />
            : <section className="co-account-start">
              <span>START WITH THE APP</span>
              <h2>One app. Your OC.</h2>
              <p>Download OC, open it, then choose where to begin. No terminal or browser port to find.</p>
              <ol>
                <li><strong>Download and open OC</strong><p>The same app for Windows and Mac.</p></li>
                <li><strong>Start here or join your OC</strong><p>Start one Brain, or connect to its reachable address. Never a silent second copy.</p></li>
                <li><strong>Connect Agents when you are ready</strong><p>Each machine and its execution permissions are approved separately.</p></li>
              </ol>
              <a className="co-home-primary-action" href="/#downloads">Download OC <span aria-hidden="true">↓</span></a>
              <a href="contextoctopus://open">Already installed? Open OC</a>
            </section>}
          <details className="co-account-advanced"><summary>Advanced: unattended server installation</summary>
            <p>The same OC can run on a server you control. Keep the desktop app as your entry point; supported command-line installation remains available for headless environments.</p>
            <a href={`${ACCOUNT_HOME_PATH}?advanced=server`}>Review server installation options</a>
          </details>
          <p className="co-account-billing-note">Local use starts free. {home.billing_mode === "preview" ? "Plan upgrades are a preview: no card, subscription, or charge." : "Plan availability is shown for the selected OC."}</p>
        </section>
      </div>}
      <CustodyStrip />
    </main>
    <footer className="co-home-footer"><span>ContextOctopus · Account settings</span><a href="/handbook/">Handbook</a><a href="/privacy.html">Privacy</a></footer>
  </div>;
}

export function HomeApplication() {
  const [pendingClaim, setPendingClaim] = useState(pendingClaimCode);
  const session = useQuery(homeQueries.current());
  const catalog = useQuery(homeQueries.catalog());
  useEffect(() => { document.title = `Account · ${PRODUCT_NAME}`; }, []);

  if (session.isPending) return <main className="co-home-recovery" aria-busy="true"><span>CONTEXTOCTOPUS / ACCOUNT</span><h1>Opening account settings…</h1><p>Checking your account and linked OC installations.</p></main>;
  if (session.isError) return <main className="co-home-recovery"><span>ACCOUNT / CONNECTION</span><h1>Account settings could not be reached.</h1><p>{session.error.message}</p><p>Your private Workspace remains independent of this account connection.</p><button type="button" onClick={() => void session.refetch()}>Try again</button></main>;
  if (session.data.kind === "anonymous") return <OfficialAdmission serverLoginUrl={session.data.loginUrl} />;
  if (pendingClaim) return <ClaimReview home={session.data.home} code={pendingClaim} onFinished={() => {
    try { sessionStorage.removeItem("contextoctopus.pendingClaim"); } catch { /* storage is optional */ }
    setPendingClaim(null);
  }} />;
  return <HomeBody home={session.data.home} catalog={catalog.data} catalogError={catalog.error} retryCatalog={() => void catalog.refetch()} />;
}

import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import type {
  HomeCatalogView,
  HomeInstanceView,
  HomePlacement,
  HomeView,
} from "@oc/contract/home";
import { admissionApi, homeQueries } from "@/query";
import { COCKPIT_HOME_PATH, PRODUCT_MARK, PRODUCT_NAME } from "@/platform/product-entry";

const placementCopy: Readonly<Record<HomePlacement, {
  readonly ordinal: string;
  readonly title: string;
  readonly description: string;
  readonly note: string;
}>> = {
  local: {
    ordinal: "01",
    title: "This computer",
    description: "Best for a first private workspace and local Agents.",
    note: "Docker Desktop or Docker Engine",
  },
  recommended_cloud: {
    ordinal: "02",
    title: "A new private cloud",
    description: "Always on, with a guided provider setup.",
    note: "You own the cloud account and bill",
  },
  existing_server: {
    ordinal: "03",
    title: "An existing server",
    description: "Use a machine you already run for Agents or tools.",
    note: "Linux host with Docker",
  },
};

function ProductHeader({ home }: { readonly home: HomeView }) {
  return <header className="co-home-header">
    <a className="co-home-brand" href="/" aria-label={`${PRODUCT_NAME} website`}>
      <span aria-hidden="true">{PRODUCT_MARK}</span>
      <strong>{PRODUCT_NAME}</strong>
      <small>Home</small>
    </a>
    <div className="co-home-account">
      <span>{home.account.display_name || home.account.email}</span>
      <small>{home.account.email}</small>
    </div>
    <button type="button" onClick={() => admissionApi.logout()}>Sign out</button>
  </header>;
}

function CustodyStrip() {
  return <aside className="co-custody-strip" aria-label="Data custody boundary">
    <span>YOUR DATA BOUNDARY</span>
    <div>
      <strong>Official Home</strong>
      <p>Account, plan, Instance link, and health signal.</p>
    </div>
    <i aria-hidden="true">→</i>
    <div>
      <strong>Your private Instance</strong>
      <p>Projects, work, expert teams, and Agent history.</p>
    </div>
    <em>We do not host your working data.</em>
  </aside>;
}

function OfficialAdmission({ serverLoginUrl }: { readonly serverLoginUrl: string | null }) {
  const entry = useMemo(() => {
    const current = new URL(window.location.href);
    const error = current.searchParams.get("auth_error");
    current.searchParams.delete("auth_error");
    return {
      error,
      loginUrl: serverLoginUrl
        ?? `/api/auth/start?return_to=${encodeURIComponent(`${current.pathname}${current.search}${current.hash}`)}`,
    };
  }, [serverLoginUrl]);
  useEffect(() => {
    if (!entry.error) window.location.replace(entry.loginUrl);
  }, [entry]);
  return <main className="co-home-admission">
    <section>
      <span>CONTEXTOCTOPUS / ACCOUNT</span>
      <strong>{PRODUCT_MARK}</strong>
      <h1>{entry.error ? "Sign-in did not finish." : "Opening secure sign-in…"}</h1>
      <p>Use Google or a verified email. One account connects your official Home to every private Instance you own.</p>
      {entry.error ? <p className="co-home-admission__error" role="alert">Nothing was changed. Please try again.</p> : <p role="status">Redirecting to our identity provider.</p>}
      <a href={entry.loginUrl}>Continue to sign in</a>
    </section>
  </main>;
}

function PlacementDecision() {
  return <section className="co-home-decision" aria-labelledby="placement-title">
    <div className="co-home-decision__intro">
      <span>ONE DECISION</span>
      <h1 id="placement-title">Where should your private work system live?</h1>
      <p>The product is the same in every location. Placement does not decide what you can use or what you pay.</p>
    </div>
    <ol className="co-placement-list">
      {(Object.keys(placementCopy) as HomePlacement[]).map((placement) => {
        const copy = placementCopy[placement];
        return <li key={placement}>
          <span>{copy.ordinal}</span>
          <div><h2>{copy.title}</h2><p>{copy.description}</p><small>{copy.note}</small></div>
          <button type="button" disabled title="Installer publication gate is still in progress">
            Select <span aria-hidden="true">→</span>
          </button>
        </li>;
      })}
    </ol>
    <p className="co-home-decision__gate" role="status"><strong>Installer gate in progress.</strong> Placement is visible now; install is enabled only after signed release, backup, restore, and rollback checks pass.</p>
  </section>;
}

function planName(catalog: HomeCatalogView | undefined, id: HomeInstanceView["plan_id"]): string {
  return catalog?.plans.find((plan) => plan.id === id)?.name ?? id;
}

function ReadyInstance({ instance, catalog }: {
  readonly instance: HomeInstanceView;
  readonly catalog: HomeCatalogView | undefined;
}) {
  const components = instance.enabled_components.map((id) => (
    catalog?.components.find((component) => component.id === id)?.name ?? id
  ));
  return <section className="co-home-ready" aria-labelledby="ready-title">
    <div className="co-home-ready__copy">
      <span>PRIVATE INSTANCE / {instance.status.toUpperCase()}</span>
      <h1 id="ready-title">Continue where your Agents left off.</h1>
      <p>Your official Home found the private Instance linked to this account. Working data stays there.</p>
      <a className="co-home-primary-action" href={instance.cockpit_path || COCKPIT_HOME_PATH}>Open Cockpit <span aria-hidden="true">→</span></a>
    </div>
    <dl className="co-instance-sheet">
      <div><dt>Instance</dt><dd>{instance.name}</dd><dd className="co-instance-note">{instance.id}</dd></div>
      <div><dt>Signal</dt><dd data-state={instance.status}>{instance.status.replaceAll("_", " ")}</dd><dd className="co-instance-note">{instance.status_reason}</dd></div>
      <div><dt>Placement</dt><dd>{placementCopy[instance.placement].title}</dd><dd className="co-instance-note">{placementCopy[instance.placement].note}</dd></div>
      <div><dt>Plan</dt><dd>{planName(catalog, instance.plan_id)}</dd><dd className="co-instance-note">Bound to this Instance</dd></div>
      <div className="co-instance-sheet__components"><dt>Components</dt><dd>{components.join(" · ")}</dd><dd className="co-instance-note">Core lifecycle is always included</dd></div>
    </dl>
  </section>;
}

function HomeBody({ home, catalog }: {
  readonly home: HomeView;
  readonly catalog: HomeCatalogView | undefined;
}) {
  const primary = home.instances.find((instance) => instance.id === home.primary_instance_id)
    ?? home.instances[0] ?? null;
  return <div className="co-home-frame">
    <a className="co-home-skip" href="#co-home-main">Skip to your Instance</a>
    <ProductHeader home={home} />
    <main id="co-home-main">
      {primary ? <ReadyInstance instance={primary} catalog={catalog} /> : <PlacementDecision />}
      <CustodyStrip />
      {home.instances.length > 1 ? <section className="co-other-instances" aria-labelledby="other-instances-title">
        <span>OTHER INSTANCES</span><h2 id="other-instances-title">Continue elsewhere</h2>
        <ul>{home.instances.filter((instance) => instance.id !== primary?.id).map((instance) => <li key={instance.id}>
          <div><strong>{instance.name}</strong><small>{placementCopy[instance.placement].title} · {instance.status.replaceAll("_", " ")}</small></div>
          <a href={instance.cockpit_path}>Open <span aria-hidden="true">→</span></a>
        </li>)}</ul>
      </section> : null}
    </main>
    <footer className="co-home-footer"><span>ContextOctopus Home</span><a href="/handbook/">Handbook</a><a href="/privacy.html">Privacy</a></footer>
  </div>;
}

export function HomeApplication() {
  const session = useQuery(homeQueries.current());
  const catalog = useQuery(homeQueries.catalog());
  useEffect(() => { document.title = `Home · ${PRODUCT_NAME}`; }, []);

  if (session.isPending) return <main className="co-home-recovery" aria-busy="true"><span>CONTEXTOCTOPUS / HOME</span><h1>Finding your private work system.</h1><p>Checking the official account and Instance link.</p></main>;
  if (session.isError) return <main className="co-home-recovery"><span>HOME / CONNECTION</span><h1>Home could not be reached.</h1><p>{session.error.message}</p><button type="button" onClick={() => void session.refetch()}>Try again</button></main>;
  if (session.data.kind === "anonymous") return <OfficialAdmission serverLoginUrl={session.data.loginUrl} />;
  return <HomeBody home={session.data.home} catalog={catalog.data} />;
}

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { HomeCatalogView, HomeInstanceView, HomeView } from "@oc/contract/home";
import { forgetSession, rememberSession } from "../src/session-hint.js";
import { AccountMenu } from "./AccountMenu";
import { admissionApi, homeApi, homeQueries, officialLoginUrl } from "./api";
import { componentCopy, placementCopy, planCopy, statusCopy } from "./copy";
import { useT } from "./i18n";
import { Mark } from "./Mark";
import { ComponentsSheet, UpgradeSheet } from "./sheets";

const CLAIM_KEY = "contextoctopus.pendingClaim";

/**
 * Asks the installed OC app to open one OC. Only an OC with its own web address
 * can be handed over this way.
 */
export function clientConnectHref(cockpitLocation: string): string | null {
  if (!/^https?:\/\//.test(cockpitLocation)) return null;
  try {
    return `contextoctopus://connect?origin=${encodeURIComponent(new URL(cockpitLocation).origin)}`;
  } catch {
    return null;
  }
}

function Page({ home, children }: { readonly home?: HomeView; readonly children: ReactNode }) {
  const { t } = useT();
  return <>
    <header className="site-header">
      <div className="wrap">
        <a className="brand" href={home ? "/account" : "/#top"} aria-label="ContextOctopus"><Mark /><span>ContextOctopus</span></a>
        <div className="header-actions">
          <button className="lang-toggle" type="button" data-lang-toggle aria-label="Switch language / 切换语言">{t("中文", "English")}</button>
          {home ? <AccountMenu email={home.account.email} displayName={home.account.display_name} onLogout={() => {
            forgetSession();
            admissionApi.logout();
          }} /> : null}
        </div>
      </div>
    </header>
    <main id="main" className="account wrap">{children}</main>
  </>;
}

/** A single centred message: signing in, loading, or something to confirm. */
function Moment({ children }: { readonly children: ReactNode }) {
  return <section className="moment">{children}</section>;
}

function SignIn({ loginAvailable, claiming }: { readonly loginAvailable: boolean; readonly claiming: boolean }) {
  const { t } = useT();
  const entry = useMemo(() => {
    const current = new URL(window.location.href);
    const error = current.searchParams.get("auth_error");
    current.searchParams.delete("auth_error");
    return { error, loginUrl: officialLoginUrl(`${current.pathname}${current.search}`) };
  }, []);
  const problem = entry.error === "cancelled"
    ? t("Sign-in was cancelled. Nothing changed.", "登录已取消，没有任何更改。")
    : entry.error === "sign_in_expired"
      ? t("That sign-in took too long. Please start again.", "这次登录超时了，请重新开始。")
      : entry.error
        ? t("Sign-in did not finish. Nothing changed. Please try again.", "登录没有完成，没有任何更改。请再试一次。")
        : null;
  return <Page>
    <Moment>
      <Mark className="moment-mark" />
      <h1>{claiming ? t("One last step", "最后一步") : t("Welcome to ContextOctopus", "欢迎使用 ContextOctopus")}</h1>
      <p>{claiming
        ? t("Sign in to confirm that the OC you just installed is yours.", "登录后确认刚安装的 OC 属于你。")
        : t("Sign in to see your OC and your plan.", "登录后查看你的 OC 和套餐。")}</p>
      {problem ? <p className="notice notice-bad" role="alert">{problem}</p> : null}
      {loginAvailable
        ? <a className="btn btn-primary btn-lg" href={entry.loginUrl}>{t("Continue with Google or email", "使用 Google 或邮箱继续")}</a>
        : <p className="notice notice-bad" role="alert">{t("Sign-in is not available right now. Please try again later.", "暂时无法登录，请稍后再试。")}</p>}
      <p className="fine">{t("No account yet? The same button creates one.", "还没有账户？同一个按钮即可注册。")}</p>
      {claiming ? null : <p className="fine">{t("New to OC?", "还没用过 OC？")} <a className="link" href="/#downloads">{t("Download it first", "先去下载")}</a></p>}
    </Moment>
  </Page>;
}

function ClaimReview({ home, code, onFinished }: {
  readonly home: HomeView;
  readonly code: string;
  readonly onFinished: () => void;
}) {
  const { t } = useT();
  const queryClient = useQueryClient();
  const preview = useQuery({ queryKey: ["home", "claim-preview", code], queryFn: () => homeApi.previewClaim(code), retry: false });
  const accept = useMutation({
    mutationFn: () => homeApi.acceptClaim(code),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: homeQueries.current().queryKey });
      onFinished();
    },
  });
  return <Page home={home}>
    <Moment>
      <Mark className="moment-mark" />
      {preview.isPending ? <>
        <h1>{t("Checking your OC…", "正在核对你的 OC…")}</h1>
        <p role="status">{t("This takes a moment.", "稍等片刻。")}</p>
      </> : preview.isError ? <>
        <h1>{t("This link no longer works", "这个链接已经失效")}</h1>
        <p role="alert">{t("It may have expired or been used already. Go back to OC and it will show you a new one.", "它可能已过期或已被使用。回到 OC，它会给你一个新的链接。")}</p>
        <button className="btn btn-ghost" type="button" onClick={onFinished}>{t("Go to my OC", "前往我的 OC")}</button>
      </> : <>
        <h1>{t("Is this your OC?", "这是你的 OC 吗？")}</h1>
        <p>{t("Confirm to link it to your account. This shares who you are and your plan, never your work.", "确认后它会与你的账户关联。这只会共享你的身份和套餐，不会共享你的工作内容。")}</p>
        <dl className="facts">
          <div><dt>{t("Name", "名称")}</dt><dd>{preview.data.instance_name}</dd></div>
          <div><dt>{t("Where", "位置")}</dt><dd>{t(...placementCopy[preview.data.placement])}</dd></div>
          {preview.data.version ? <div><dt>{t("Version", "版本")}</dt><dd>{preview.data.version}</dd></div> : null}
        </dl>
        {accept.isError ? <p className="notice notice-bad" role="alert">{t("Could not link it. Please try again.", "关联失败，请再试一次。")}</p> : null}
        <div className="moment-actions">
          <button className="btn btn-primary btn-lg" type="button" onClick={() => accept.mutate()} disabled={accept.isPending}>
            {accept.isPending ? t("Linking…", "正在关联…") : t("Yes, it is mine", "是的，这是我的")}
          </button>
          <button className="btn btn-ghost btn-lg" type="button" onClick={onFinished} disabled={accept.isPending}>{t("No", "不是")}</button>
        </div>
        <details className="download-integrity">
          <summary>{t("Security details", "安全信息")}</summary>
          <p>{t("If OC shows a security code, it should begin with:", "如果 OC 显示了安全码，它应以此开头：")} <code>{preview.data.key_fingerprint.slice(0, 16)}</code></p>
          <p>{t("This link can be used once and expires at", "此链接只能使用一次，失效时间：")} {new Date(preview.data.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</p>
        </details>
      </>}
    </Moment>
  </Page>;
}

function pendingClaimCode(): string | null {
  const fromHash = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("claim");
  try {
    if (fromHash) {
      sessionStorage.setItem(CLAIM_KEY, fromHash);
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
      return fromHash;
    }
    return sessionStorage.getItem(CLAIM_KEY);
  } catch {
    if (fromHash) window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
    return fromHash;
  }
}

function planState(instance: HomeInstanceView): readonly [string, string] | null {
  if (instance.plan_id === "free") return null;
  if (instance.plan_id === "enterprise" && instance.activation_status === "free") return ["Managed by your organization", "由你的组织管理"];
  if (instance.activation_status === "ready") return null;
  if (instance.activation_status === "activating") return ["Turning on…", "正在开通…"];
  if (instance.activation_status === "needs_attention") return ["Needs attention. Open this OC to finish.", "需要处理，请打开这个 OC 完成开通。"];
  return ["Waiting to turn on", "等待开通"];
}

function OcCard({ instance, catalog, billingEnabled }: {
  readonly instance: HomeInstanceView;
  readonly catalog: HomeCatalogView | undefined;
  readonly billingEnabled: boolean;
}) {
  const { t } = useT();
  const [sheet, setSheet] = useState<"upgrade" | "components" | null>(null);
  const status = statusCopy[instance.status];
  const pro = catalog?.plans.find((plan) => plan.id === "personal_pro" && plan.billing);
  const state = planState(instance);
  const connectHref = clientConnectHref(instance.cockpit_path);
  const features = instance.enabled_components
    .filter((id) => id !== "core")
    .map((id) => (componentCopy[id] ? t(...componentCopy[id].name) : id));
  return <article className="card oc" aria-labelledby={`oc-${instance.id}`}>
    <header>
      <div>
        <h2 id={`oc-${instance.id}`}>{instance.name}</h2>
        <p>{t(...placementCopy[instance.placement])}{instance.version ? ` · ${t("Version", "版本")} ${instance.version}` : ""}</p>
      </div>
      <span className="status" data-state={instance.status}>{t(...status.label)}</span>
    </header>
    {status.summary ? <p className="oc-summary">{t(...status.summary)}</p> : null}
    <div className="oc-actions">
      {/* Opening goes through the official launcher, which hands over to the OC's own sign-in. */}
      <a className="btn btn-primary" href={`/api/home/cockpits/${encodeURIComponent(instance.id)}/open`}>{t(...status.action)}</a>
      {connectHref ? <a className="btn btn-ghost" href={connectHref}>{t("Open in the OC app", "在 OC 应用中打开")}</a> : null}
    </div>
    {instance.placement === "local" ? <p className="fine">{t("This OC opens only on the computer where it is installed.", "这个 OC 只能在安装它的那台电脑上打开。")}</p> : null}
    <dl className="oc-rows">
      <div>
        <dt>{t("Plan", "套餐")}</dt>
        <dd>{t(...planCopy[instance.plan_id])}{state ? <small>{t(...state)}</small> : null}</dd>
        {billingEnabled && instance.plan_id === "free" && pro
          ? <button className="link" type="button" onClick={() => setSheet("upgrade")}>{t("See Personal Pro", "了解 Personal Pro")}</button> : null}
      </div>
      <div>
        <dt>{t("Features", "功能")}</dt>
        <dd>{features.length ? features.join(" · ") : t("Basics only", "仅基础功能")}</dd>
        <button className="link" type="button" onClick={() => setSheet("components")} disabled={!catalog}>{t("Change", "更改")}</button>
      </div>
    </dl>
    {sheet === "upgrade" && catalog && pro
      ? <UpgradeSheet instance={instance} catalogVersion={catalog.version} plan={pro} onClose={() => setSheet(null)} /> : null}
    {sheet === "components" && catalog
      ? <ComponentsSheet instance={instance} catalog={catalog} onClose={() => setSheet(null)} /> : null}
  </article>;
}

function MyOc({ home, catalog, catalogFailed, retryCatalog }: {
  readonly home: HomeView;
  readonly catalog: HomeCatalogView | undefined;
  readonly catalogFailed: boolean;
  readonly retryCatalog: () => void;
}) {
  const { t } = useT();
  // The OC the person uses most comes first.
  const instances = [...home.instances].sort((a, b) => Number(b.id === home.primary_instance_id) - Number(a.id === home.primary_instance_id));
  return <Page home={home}>
    <h1 className="account-title">{t("My OC", "我的 OC")}</h1>
    {catalogFailed ? <p className="notice" role="alert">
      {t("Plans and features could not be loaded. Your OC is not affected.", "套餐和功能信息加载失败，你的 OC 不受影响。")}{" "}
      <button className="link" type="button" onClick={retryCatalog}>{t("Try again", "重试")}</button>
    </p> : null}
    {instances.length ? <>
      <div className="oc-list">
        {instances.map((instance) => <OcCard key={instance.id} instance={instance} catalog={catalog} billingEnabled={home.billing_mode === "preview"} />)}
      </div>
      <a className="add-oc" href="/#downloads"><span aria-hidden="true">+</span>{t("Install OC on another computer or server", "在另一台电脑或服务器上安装 OC")}</a>
    </> : <section className="card empty">
      <Mark className="moment-mark" />
      <h2>{t("You do not have an OC yet", "你还没有 OC")}</h2>
      <p>{t("Download OC, open it and click Start. It appears here once you confirm it is yours.", "下载 OC，打开后点「开始使用」。确认它属于你之后，它就会出现在这里。")}</p>
      <a className="btn btn-primary btn-lg" href="/#downloads">{t("Download OC", "下载 OC")}</a>
    </section>}
    <p className="account-foot">{t("We keep only your account and your plan. Your work stays on your OC.", "我们只保存你的账户和套餐，你的工作内容始终留在你的 OC 上。")}</p>
  </Page>;
}

export function HomeApplication() {
  const { t, language } = useT();
  const [pendingClaim, setPendingClaim] = useState(pendingClaimCode);
  const session = useQuery(homeQueries.current());
  const signedIn = session.data?.kind === "ready";
  const catalog = useQuery({ ...homeQueries.catalog(), enabled: signedIn });
  useEffect(() => {
    document.title = `${t("My OC", "我的 OC")} · ContextOctopus`;
  }, [language, t]);
  useEffect(() => {
    if (session.data?.kind === "ready") rememberSession();
    else if (session.data?.kind === "anonymous") forgetSession();
  }, [session.data?.kind]);

  if (session.isPending) {
    return <Page><Moment><Mark className="moment-mark" /><p role="status" aria-busy="true">{t("Opening your account…", "正在打开你的账户…")}</p></Moment></Page>;
  }
  if (session.isError) {
    return <Page><Moment>
      <Mark className="moment-mark" />
      <h1>{t("We cannot reach your account right now", "暂时无法连接到你的账户")}</h1>
      <p>{t("Your OC keeps working without it. Please try again in a moment.", "你的 OC 不受影响，可以照常使用。请稍后再试。")}</p>
      <button className="btn btn-primary" type="button" onClick={() => void session.refetch()}>{t("Try again", "重试")}</button>
    </Moment></Page>;
  }
  if (session.data.kind === "anonymous") {
    return <SignIn loginAvailable={session.data.loginUrl !== null} claiming={pendingClaim !== null} />;
  }
  if (pendingClaim) {
    return <ClaimReview home={session.data.home} code={pendingClaim} onFinished={() => {
      try { sessionStorage.removeItem(CLAIM_KEY); } catch { /* storage is optional */ }
      setPendingClaim(null);
    }} />;
  }
  return <MyOc home={session.data.home} catalog={catalog.data} catalogFailed={catalog.isError} retryCatalog={() => void catalog.refetch()} />;
}

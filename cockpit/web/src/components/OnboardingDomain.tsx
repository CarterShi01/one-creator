import { useState } from "react";
import { DomainHeading } from "./DomainBits";
import { HandsPanel } from "./HandsPanel";
import { GUIDE, GUIDE_INTRO, type GuideBlock } from "../onboarding";

/**
 * The onboarding page: a getting-started path for a new collaborator, with
 * content defined separately.
 *
 * Deliberately laid out differently from the truth domains: a domain is
 * for scanning — exception-first, cards side by side, easy to skip past —
 * while this page is for following along, and must be a single ordered
 * column. Laying it out as two columns of cards would look nicer, but a
 * person would lose track of what comes next.
 *
 * Code blocks get a copy button — the most common failure on an
 * onboarding page isn't misunderstanding, it's a hand-typed command with
 * one mistyped character.
 */
export function OnboardingDomain() {
  return (
    <section className="grid max-w-[860px] gap-5">
      <DomainHeading title="接入" eyebrow="Connections" description="连接设备、获取凭据，并完成首次使用所需的基础配置。" level={2} />

      <p className="m-0 text-[13px] leading-relaxed" style={{ color: "var(--ink-dim)" }}>
        <Rich text={GUIDE_INTRO} />
      </p>

      {/*
        "my hands" sits at the very top of this page. Not another domain,
        it's the step this page was missing: everything below explains how
        to use the system once connected, but before that you need a key —
        one that used to require finding the founder to ssh into the core
        machine and issue by hand.
      */}
      <article
        className="grid gap-2.5 rounded-[10px] border p-4"
        style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
      >
        <HandsPanel />
      </article>

      {GUIDE.map((s) => (
        <article
          key={s.id}
          className="grid gap-2.5 rounded-[10px] border p-4"
          style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
        >
          <div className="flex items-baseline gap-2.5">
            <span
              className="mono grid h-[22px] min-w-[22px] flex-none place-items-center rounded-md border px-1 text-[11px]"
              style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
            >
              {s.step}
            </span>
            <h2 className="m-0 text-[15px]" style={{ color: "var(--ink)" }}>
              {s.title}
            </h2>
          </div>

          {/* "why" comes before every step — following instructions without
              knowing why leads to a wrong turn at the first thing that
              doesn't match exactly. */}
          <p className="m-0 text-xs leading-relaxed" style={{ color: "var(--muted)" }}>
            <Rich text={s.why} />
          </p>

          {s.blocks.map((b, i) => (
            <Block key={i} block={b} />
          ))}
        </article>
      ))}

      <p className="m-0 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>
        这一页是<b>静态文案</b>,不是从大脑投影来的真相 —— 它会和 one-creator 的{" "}
        <span className="mono">docs/</span>、<span className="mono">distribution/</span> 漂移。
        命令对不上时以 repo 为准,并回头修这一页。
      </p>
    </section>
  );
}

function Block({ block }: { block: GuideBlock }) {
  if (block.kind === "code") return <CodeBlock code={block.code} />;

  if (block.kind === "warn") {
    return (
      <p
        className="m-0 rounded-lg border px-3 py-2 text-xs leading-relaxed"
        style={{ borderColor: "var(--warn)", background: "var(--warn-ghost)", color: "var(--ink-dim)" }}
      >
        <Rich text={block.text} />
      </p>
    );
  }

  if (block.kind === "list") {
    return (
      <ul className="m-0 grid list-disc gap-1.5 pl-5 text-xs leading-relaxed" style={{ color: "var(--ink-dim)" }}>
        {block.items.map((it, i) => (
          <li key={i}>
            <Rich text={it} />
          </li>
        ))}
      </ul>
    );
  }

  return (
    <p className="m-0 text-xs leading-relaxed" style={{ color: "var(--ink-dim)" }}>
      <Rich text={block.text} />
    </p>
  );
}

function CodeBlock({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);

  return (
    <div className="relative">
      <pre
        className="mono m-0 overflow-x-auto rounded-lg border p-3 text-[11px] leading-relaxed"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
      >
        {code}
      </pre>
      <button
        type="button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          } catch {
            // when the clipboard API is blocked by browser policy (non-HTTPS
            // or no permission), this doesn't error out — the command is
            // right there, selectable and copyable by hand
          }
        }}
        className="absolute top-2 right-2 rounded-md border px-1.5 py-0.5 text-[11px]"
        style={{
          borderColor: "var(--line2)",
          background: "var(--panel2)",
          color: copied ? "var(--ok)" : "var(--muted)",
        }}
      >
        {copied ? "已复制" : "复制"}
      </button>
    </div>
  );
}

/**
 * A minimal inline markup parser recognizing only bold and inline code.
 *
 * No markdown library is imported — this page's copy is authored by us,
 * never user input, and these two forms are all it ever needs; pulling in
 * a full renderer (and its XSS surface) for two markers isn't worth it.
 */
function Rich({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) => {
        if (p.startsWith("**") && p.endsWith("**")) {
          return (
            <b key={i} style={{ color: "var(--ink)" }}>
              {p.slice(2, -2)}
            </b>
          );
        }
        if (p.startsWith("`") && p.endsWith("`")) {
          return (
            <code key={i} className="mono rounded px-1" style={{ background: "var(--panel)" }}>
              {p.slice(1, -1)}
            </code>
          );
        }
        return p;
      })}
    </>
  );
}

import { useState } from "react";
import { DomainHeading } from "./DomainBits";
import { HandsPanel } from "./HandsPanel";
import { GUIDE, GUIDE_INTRO, type GuideBlock } from "../onboarding";

/**
 * 「接入」页 —— 新协作者的上手路径(内容见 `../onboarding.ts`)。
 *
 * 排版上刻意和三个真相域**不同**:域是"扫描"用的(异常优先、卡片并排、能一眼跳过),
 * 这一页是"照着做"用的 —— 必须是**一条单列的、有序的路**。把它排成两列卡片会好看,
 * 但人会不知道下一步在哪。
 *
 * 代码块给复制按钮:上手页里最常见的失败不是看不懂,是手抄命令抄错一个字符。
 */
export function OnboardingDomain() {
  return (
    <section className="grid max-w-[860px] gap-5">
      <DomainHeading title="接入" />

      <p className="m-0 text-[13px] leading-relaxed" style={{ color: "var(--ink-dim)" }}>
        <Rich text={GUIDE_INTRO} />
      </p>

      {/*
        「我的手」放在这一页的**最前面**(实施计划 W4)。
        它不是又一个域,是这一页原本就缺的第一步:下面的指南讲"接上之后怎么用",
        而在此之前你得先有一把钥匙 —— 那把钥匙以前只能找创始人 ssh 进核心机去发。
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

          {/* 「为什么」排在所有步骤之前:照着做而不知道为什么,遇到第一个变化就会走错 */}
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
        <span className="mono">docs/</span>、<span className="mono">team/materialize/</span> 漂移。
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
            // 剪贴板被浏览器策略挡住(非 HTTPS / 无权限)时不报错:命令就在上面,选中复制即可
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
 * 极小的行内标记:只认 `**粗**` 与 `` `代码` ``。
 *
 * 不引 markdown 库 —— 这一页的文案是我们自己写的、不是用户输入,需要的表达就这两种;
 * 为两个标记引一个渲染器(以及它的 XSS 面)不划算。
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

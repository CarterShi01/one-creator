import type { ReactNode } from "react";

/** 三真相域共用的小件:域标题 / 无关注项提示 / 元信息 chip。 */

export function DomainHeading({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <h1 className="m-0 text-[18px] leading-tight" style={{ color: "var(--ink)" }}>
        {title}
      </h1>
      <small style={{ color: "var(--muted)" }}>{hint}</small>
    </div>
  );
}

export function EmptyNotice({ text }: { text: string }) {
  return (
    <p
      className="m-0 max-w-[980px] rounded-[10px] border px-3 py-2.5"
      style={{ borderColor: "var(--line)", background: "var(--panel2)", color: "var(--muted)" }}
    >
      {text}
    </p>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-full border px-[7px] py-[3px]" style={{ borderColor: "var(--line2)" }}>
      {children}
    </span>
  );
}

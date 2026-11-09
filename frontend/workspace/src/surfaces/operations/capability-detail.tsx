import { Fragment, type ReactNode } from "react";
import type { ContextureNodeKind } from "@oc/contract/role-map";

type CapabilityKind = Exclude<ContextureNodeKind, "role">;

function inlineMarkdown(value: string): ReactNode[] {
  const parts = value.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={index}>{part.slice(1, -1)}</code>;
    return <Fragment key={index}>{part}</Fragment>;
  });
}

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isTableDivider(line: string): boolean {
  return /^\s*\|?(?:\s*:?-{3,}:?\s*\|)+(?:\s*:?-{3,}:?\s*)\|?\s*$/.test(line);
}

/**
 * Render the trusted, repository-owned Skill procedure without injecting HTML.
 * The supported block vocabulary matches the Team Skill bodies: headings,
 * paragraphs, quotes, ordered/unordered steps, tables and fenced code.
 */
export function ProcedureDocument({ value }: { readonly value: string }) {
  const lines = value.replaceAll("\r\n", "\n").split("\n");
  const blocks: ReactNode[] = [];
  let index = 0;
  const startsBlock = (line: string, next = "") => !line.trim()
    || /^#{1,4}\s+/.test(line)
    || /^```/.test(line)
    || /^>\s?/.test(line)
    || /^\s*(?:[-*]|\d+\.)\s+/.test(line)
    || /^\s*(?:---+|\*\*\*+)\s*$/.test(line)
    || (line.includes("|") && isTableDivider(next));

  while (index < lines.length) {
    const line = lines[index] ?? "";
    if (!line.trim()) { index += 1; continue; }

    const fence = /^```([^\s]*)/.exec(line);
    if (fence) {
      const body: string[] = [];
      index += 1;
      while (index < lines.length && !/^```/.test(lines[index] ?? "")) body.push(lines[index++] ?? "");
      if (index < lines.length) index += 1;
      blocks.push(<pre key={`code-${index}`} data-language={fence[1] || undefined}><code>{body.join("\n")}</code></pre>);
      continue;
    }

    const heading = /^(#{1,4})\s+(.+)$/.exec(line);
    if (heading) {
      const level = heading[1]!.length;
      const content = inlineMarkdown(heading[2]!);
      blocks.push(level === 1 ? <h2 key={`h-${index}`}>{content}</h2>
        : level === 2 ? <h3 key={`h-${index}`}>{content}</h3>
          : <h4 key={`h-${index}`}>{content}</h4>);
      index += 1;
      continue;
    }

    if (line.includes("|") && isTableDivider(lines[index + 1] ?? "")) {
      const headers = cells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && (lines[index] ?? "").includes("|") && (lines[index] ?? "").trim()) rows.push(cells(lines[index++] ?? ""));
      blocks.push(<div className="oc-m8-procedure-table-wrap" key={`table-${index}`}><table><thead><tr>{headers.map((cell, cellIndex) => <th key={cellIndex}>{inlineMarkdown(cell)}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, cellIndex) => <td key={cellIndex}>{inlineMarkdown(cell)}</td>)}</tr>)}</tbody></table></div>);
      continue;
    }

    if (/^>\s?/.test(line)) {
      const quote: string[] = [];
      while (index < lines.length && /^>\s?/.test(lines[index] ?? "")) quote.push((lines[index++] ?? "").replace(/^>\s?/, ""));
      blocks.push(<blockquote key={`quote-${index}`}>{inlineMarkdown(quote.join(" "))}</blockquote>);
      continue;
    }

    const list = /^\s*(?<marker>[-*]|\d+\.)\s+(?<body>.+)$/.exec(line);
    if (list?.groups) {
      const ordered = /\d+\./.test(list.groups.marker!);
      const items: string[] = [];
      while (index < lines.length) {
        const match = /^\s*(?<marker>[-*]|\d+\.)\s+(?<body>.+)$/.exec(lines[index] ?? "");
        if (!match?.groups || /\d+\./.test(match.groups.marker!) !== ordered) break;
        let body = match.groups.body!;
        index += 1;
        while (index < lines.length && !startsBlock(lines[index] ?? "", lines[index + 1] ?? "")) body += ` ${lines[index++]!.trim()}`;
        items.push(body);
      }
      const children = items.map((item, itemIndex) => <li key={itemIndex}>{inlineMarkdown(item)}</li>);
      blocks.push(ordered ? <ol key={`list-${index}`}>{children}</ol> : <ul key={`list-${index}`}>{children}</ul>);
      continue;
    }

    if (/^\s*(?:---+|\*\*\*+)\s*$/.test(line)) {
      blocks.push(<hr key={`rule-${index}`} />);
      index += 1;
      continue;
    }

    const paragraph: string[] = [line.trim()];
    index += 1;
    while (index < lines.length && !startsBlock(lines[index] ?? "", lines[index + 1] ?? "")) paragraph.push(lines[index++]!.trim());
    blocks.push(<p key={`p-${index}`}>{inlineMarkdown(paragraph.join(" "))}</p>);
  }

  return <div className="oc-m8-procedure-document">{blocks}</div>;
}

function schemaRecord(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function typeLabel(schema: Record<string, unknown>): string {
  if (typeof schema.type === "string") return schema.type;
  if (Array.isArray(schema.type)) return schema.type.map(String).join(" | ");
  if (Array.isArray(schema.enum)) return "enum";
  const choices = Array.isArray(schema.anyOf) ? schema.anyOf : Array.isArray(schema.oneOf) ? schema.oneOf : [];
  const types = choices.map(schemaRecord).filter((item): item is Record<string, unknown> => Boolean(item)).map(typeLabel);
  return types.length ? types.join(" | ") : "value";
}

export function ToolInputContract({ schema }: { readonly schema?: Readonly<Record<string, unknown>> }) {
  const properties = schemaRecord(schema?.properties);
  const required = new Set(Array.isArray(schema?.required) ? schema.required.map(String) : []);
  const parameters = properties ? Object.entries(properties) : [];
  return <div className="oc-m8-tool-contract">
    {parameters.length ? <div className="oc-m8-tool-parameters">{parameters.map(([name, raw]) => {
      const field = schemaRecord(raw) ?? {};
      const description = typeof field.description === "string" ? field.description : "未声明额外参数说明。";
      const hasDefault = Object.hasOwn(field, "default");
      return <article key={name}><header><code>{name}</code><span>{required.has(name) ? "必填" : "可选"}</span><em>{typeLabel(field)}</em></header><p>{description}</p>{Array.isArray(field.enum) ? <small>可选值 · {field.enum.map(String).join(" · ")}</small> : null}{hasDefault ? <small>默认值 · {JSON.stringify(field.default)}</small> : null}</article>;
    })}</div> : <p className="oc-m8-tool-no-input">无需参数。调用时传入空对象即可。</p>}
    <details><summary>查看原始 JSON Schema</summary><pre><code>{JSON.stringify(schema ?? { type: "object", properties: {} }, null, 2)}</code></pre></details>
  </div>;
}

export function DisclosurePath({ kind }: { readonly kind: CapabilityKind }) {
  const steps = kind === "skill"
    ? [["ROUTE", "description", "判断何时该用"], ["OPEN", "instructions", "读取完整流程"], ["DO", "model", "模型执行并判断"]]
    : [["ROUTE", "description", "判断何时该调"], ["FILL", "input_schema", "按契约准备参数"], ["CALL", "Contexture", "框架校验并执行"]];
  return <ol className="oc-m8-disclosure-path" aria-label={kind === "skill" ? "Skill 披露路径" : "Tool 调用路径"}>{steps.map(([verb, source, meaning]) => <li key={verb}><span>{verb}</span><strong>{source}</strong><small>{meaning}</small></li>)}</ol>;
}

import type { ReactNode } from "react";

function safeHref(raw: string): string | null {
  const value = raw.trim();
  return /^(https?:\/\/|mailto:|\/)/i.test(value) ? value : null;
}

/** 极小、安全的 inline Markdown 投影；不使用 dangerouslySetInnerHTML。 */
function inline(text: string, keyPrefix: string): ReactNode[] {
  const pattern = /(`[^`\n]+`|\*\*[^*\n]+\*\*|!?\[[^\]\n]+\]\([^\s)]+\))/g;
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let index = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? cursor;
    if (start > cursor) nodes.push(text.slice(cursor, start));
    const token = match[0];
    const key = `${keyPrefix}-${index++}`;
    if (token.startsWith("`")) {
      nodes.push(<code key={key}>{token.slice(1, -1)}</code>);
    } else if (token.startsWith("**")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else {
      const image = token.startsWith("!");
      const parsed = /^!?\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      const href = parsed ? safeHref(parsed[2]) : null;
      if (parsed && href) {
        // 外部图片不自动加载，避免 tracking pixel；媒体引用以明确链接展示。
        nodes.push(
          <a key={key} href={href} target="_blank" rel="noreferrer noopener">
            {image ? `图片：${parsed[1]}` : parsed[1]}
          </a>,
        );
      } else {
        nodes.push(token);
      }
    }
    cursor = start + token.length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}

function proseBlock(raw: string, blockIndex: number): ReactNode {
  const lines = raw.split("\n");
  const children: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    const heading = /^(#{1,4})\s+(.+)$/.exec(line);
    if (heading) {
      const content = inline(heading[2], `h-${blockIndex}-${index}`);
      children.push(heading[1].length <= 2
        ? <h4 key={`h-${index}`}>{content}</h4>
        : <h5 key={`h-${index}`}>{content}</h5>);
      index += 1;
      continue;
    }
    if (/^[-*]\s+/.test(line)) {
      const items: ReactNode[] = [];
      while (index < lines.length && /^[-*]\s+/.test(lines[index])) {
        items.push(<li key={index}>{inline(lines[index].replace(/^[-*]\s+/, ""), `u-${blockIndex}-${index}`)}</li>);
        index += 1;
      }
      children.push(<ul key={`ul-${index}`}>{items}</ul>);
      continue;
    }
    if (/^\d+[.)]\s+/.test(line)) {
      const items: ReactNode[] = [];
      while (index < lines.length && /^\d+[.)]\s+/.test(lines[index])) {
        items.push(<li key={index}>{inline(lines[index].replace(/^\d+[.)]\s+/, ""), `o-${blockIndex}-${index}`)}</li>);
        index += 1;
      }
      children.push(<ol key={`ol-${index}`}>{items}</ol>);
      continue;
    }
    if (line.startsWith("> ")) {
      children.push(<blockquote key={`q-${index}`}>{inline(line.slice(2), `q-${blockIndex}-${index}`)}</blockquote>);
      index += 1;
      continue;
    }
    const paragraph: string[] = [line];
    index += 1;
    while (index < lines.length && lines[index].trim()
      && !/^(#{1,4}\s+|[-*]\s+|\d+[.)]\s+|>\s+)/.test(lines[index])) {
      paragraph.push(lines[index]);
      index += 1;
    }
    children.push(<p key={`p-${index}`}>{inline(paragraph.join("\n"), `p-${blockIndex}-${index}`)}</p>);
  }
  return <div key={`prose-${blockIndex}`}>{children}</div>;
}

/** 支持常用 Markdown 与 fenced code；所有节点经 React 转义，原始 HTML 永不执行。 */
export function MarkdownText({ text }: { text: string }) {
  const parts = text.split(/(```[^\n]*\n[\s\S]*?```)/g).filter(Boolean);
  return (
    <div className="oc-agent-markdown">
      {parts.map((part, index) => {
        if (!part.startsWith("```")) return proseBlock(part, index);
        const firstBreak = part.indexOf("\n");
        const language = part.slice(3, firstBreak).trim();
        const code = part.slice(firstBreak + 1, -3).replace(/\n$/, "");
        return (
          <figure key={`code-${index}`} className="oc-agent-code">
            {language && <figcaption>{language}</figcaption>}
            <pre><code>{code}</code></pre>
          </figure>
        );
      })}
    </div>
  );
}

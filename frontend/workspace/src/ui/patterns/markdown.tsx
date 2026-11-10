import type { ReactNode } from "react";
import { tokenizeMarkdown, type BlockToken, type InlineToken } from "./markdown-tokens";

function inline(tokens: readonly InlineToken[], key = "i"): ReactNode[] {
  return tokens.map((token, index) => {
    const id = `${key}-${index}`;
    if (token.type === "text") return token.text;
    if (token.type === "code") return <code key={id}>{token.text}</code>;
    if (token.type === "strong") return <strong key={id}>{inline(token.children, id)}</strong>;
    if (token.type === "em") return <em key={id}>{inline(token.children, id)}</em>;
    const external = /^(https?:|mailto:)/i.test(token.href);
    return <a key={id} href={token.href} {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}>{inline(token.children, id)}</a>;
  });
}

function block(token: BlockToken, index: number): ReactNode {
  const key = `b-${index}`;
  switch (token.type) {
    case "heading": {
      const Tag = `h${Math.min(token.level + 1, 6)}` as "h2";
      return <Tag key={key}>{inline(token.children, key)}</Tag>;
    }
    case "paragraph": return <p key={key}>{inline(token.children, key)}</p>;
    case "quote": return <blockquote key={key}>{inline(token.children, key)}</blockquote>;
    case "code": return <pre key={key} data-lang={token.lang || undefined}><code>{token.text}</code></pre>;
    case "rule": return <hr key={key} />;
    case "frontmatter": return <pre key={key} className="oc-markdown__frontmatter" aria-label="文件头部"><code>{token.text}</code></pre>;
    case "list": {
      const items = token.items.map((item, itemIndex) => <li key={itemIndex}>{inline(item, `${key}-${itemIndex}`)}</li>);
      return token.ordered ? <ol key={key}>{items}</ol> : <ul key={key}>{items}</ul>;
    }
  }
}

/** Read-only Markdown view: every text run is a React text node; raw HTML is shown as text. */
export function MarkdownView({ source, label }: { readonly source: string; readonly label?: string }) {
  return <article className="oc-markdown" aria-label={label}>{tokenizeMarkdown(source).map(block)}</article>;
}

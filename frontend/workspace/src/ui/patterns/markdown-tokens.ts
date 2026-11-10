/**
 * A deliberately small Markdown subset for reading space files. It produces
 * plain data (never HTML strings); the React renderer turns every text run into
 * a text node, so raw HTML in a file is shown as text, never parsed.
 */
export type InlineToken =
  | { readonly type: "text"; readonly text: string }
  | { readonly type: "code"; readonly text: string }
  | { readonly type: "strong"; readonly children: readonly InlineToken[] }
  | { readonly type: "em"; readonly children: readonly InlineToken[] }
  | { readonly type: "link"; readonly href: string; readonly children: readonly InlineToken[] };

export type BlockToken =
  | { readonly type: "heading"; readonly level: 1 | 2 | 3 | 4 | 5 | 6; readonly children: readonly InlineToken[] }
  | { readonly type: "paragraph"; readonly children: readonly InlineToken[] }
  | { readonly type: "list"; readonly ordered: boolean; readonly items: readonly (readonly InlineToken[])[] }
  | { readonly type: "quote"; readonly children: readonly InlineToken[] }
  | { readonly type: "code"; readonly lang: string; readonly text: string }
  | { readonly type: "rule" }
  | { readonly type: "frontmatter"; readonly text: string };

/** http(s), mailto and scheme-less relative links; everything else (javascript:, data:, //host) is refused. */
export function safeHref(raw: string): string | null {
  const href = raw.trim();
  // eslint-disable-next-line no-control-regex
  if (!href || /[\u0000-\u001f\u007f\s]/.test(href)) return null;
  if (/^(https?:|mailto:)/i.test(href)) return href;
  if (href.startsWith("//") || /^[a-z][a-z0-9+.-]*:/i.test(href)) return null;
  return href;
}

function merge(tokens: InlineToken[]): InlineToken[] {
  const out: InlineToken[] = [];
  for (const token of tokens) {
    const last = out.at(-1);
    if (token.type === "text" && last?.type === "text") out[out.length - 1] = { type: "text", text: last.text + token.text };
    else if (token.type !== "text" || token.text) out.push(token);
  }
  return out;
}

export function tokenizeInline(source: string): InlineToken[] {
  const out: InlineToken[] = [];
  let index = 0;
  let plain = "";
  const flush = () => { if (plain) { out.push({ type: "text", text: plain }); plain = ""; } };
  while (index < source.length) {
    const rest = source.slice(index);
    const code = /^`([^`]+)`/.exec(rest);
    if (code) { flush(); out.push({ type: "code", text: code[1]! }); index += code[0].length; continue; }
    const strong = /^(\*\*|__)(?=\S)([\s\S]*?\S)\1/.exec(rest);
    if (strong) { flush(); out.push({ type: "strong", children: tokenizeInline(strong[2]!) }); index += strong[0].length; continue; }
    const em = /^(\*|_)(?=\S)([^*_]*?\S)\1/.exec(rest);
    if (em) { flush(); out.push({ type: "em", children: tokenizeInline(em[2]!) }); index += em[0].length; continue; }
    const link = /^\[([^\]]+)\]\(([^()\s]*)\)/.exec(rest);
    if (link) {
      const href = safeHref(link[2]!);
      if (href) { flush(); out.push({ type: "link", href, children: tokenizeInline(link[1]!) }); }
      else plain += link[0];
      index += link[0].length;
      continue;
    }
    plain += source[index];
    index += 1;
  }
  flush();
  return merge(out);
}

export function tokenizeMarkdown(source: string): BlockToken[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks: BlockToken[] = [];
  let index = 0;
  if (lines[0] === "---") {
    const end = lines.indexOf("---", 1);
    if (end > 0) { blocks.push({ type: "frontmatter", text: lines.slice(1, end).join("\n") }); index = end + 1; }
  }
  let paragraph: string[] = [];
  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ type: "paragraph", children: tokenizeInline(paragraph.join(" ")) });
    paragraph = [];
  };
  while (index < lines.length) {
    const line = lines[index]!;
    const fence = /^\s*(```|~~~)\s*([\w+-]*)\s*$/.exec(line);
    if (fence) {
      flushParagraph();
      const body: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index]!.trim().startsWith(fence[1]!)) { body.push(lines[index]!); index += 1; }
      blocks.push({ type: "code", lang: fence[2] ?? "", text: body.join("\n") });
      index += 1;
      continue;
    }
    if (!line.trim()) { flushParagraph(); index += 1; continue; }
    const heading = /^(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
    if (heading) {
      flushParagraph();
      blocks.push({ type: "heading", level: heading[1]!.length as 1, children: tokenizeInline(heading[2]!) });
      index += 1;
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flushParagraph(); blocks.push({ type: "rule" }); index += 1; continue; }
    const item = /^\s*([-*+]|\d+[.)])\s+(.*)$/.exec(line);
    if (item) {
      flushParagraph();
      const ordered = /\d/.test(item[1]!);
      const items: InlineToken[][] = [];
      while (index < lines.length) {
        const current = /^\s*([-*+]|\d+[.)])\s+(.*)$/.exec(lines[index]!);
        if (!current || /\d/.test(current[1]!) !== ordered) break;
        items.push(tokenizeInline(current[2]!.replace(/^\[[ xX]\]\s+/, (box) => box.trim() === "[ ]" ? "☐ " : "☑ ")));
        index += 1;
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }
    if (/^\s*>/.test(line)) {
      flushParagraph();
      const quote: string[] = [];
      while (index < lines.length && /^\s*>/.test(lines[index]!)) { quote.push(lines[index]!.replace(/^\s*>\s?/, "")); index += 1; }
      blocks.push({ type: "quote", children: tokenizeInline(quote.join(" ")) });
      continue;
    }
    paragraph.push(line.trim());
    index += 1;
  }
  flushParagraph();
  return blocks;
}

export function isMarkdownPath(path: string, mediaType = ""): boolean {
  return /\.(md|markdown|mdx)$/i.test(path) || /^text\/markdown\b/i.test(mediaType);
}

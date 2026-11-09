import { createHash } from "node:crypto";
import { mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import MarkdownIt from "markdown-it";

const scriptDirectory = dirname(fileURLToPath(import.meta.url));

export const DEFAULT_SOURCE_DIR = resolve(scriptDirectory, "../../../docs/handbook");
export const DEFAULT_OUTPUT_DIR = resolve(scriptDirectory, "../dist/handbook");

const JOURNEY_FILES = [
  "00-start-here.md",
  "01-account.md",
  "02-connect-machine.md",
  "03-direction.md",
  "04-project.md",
  "05-choose-a-work-mode.md",
  "06-daily-loop.md",
  "07-plan-and-track-work.md",
  "08-interactive-work.md",
  "09-automatic-work.md",
  "10-agent-and-automation.md",
  "11-information-and-knowledge.md",
  "12-team.md",
  "13-recovery.md",
  "14-owner-administration.md",
  "15-reference.md",
];

const INDEX_FILE = "README.md";
const REVIEW_FILE = "90-product-review.md";
const EXPECTED_FILES = [INDEX_FILE, ...JOURNEY_FILES, REVIEW_FILE];

const stylesheet = `
:root {
  color-scheme: light;
  --canvas: #eef2f4;
  --workspace: #fbfcfc;
  --instrument: #ffffff;
  --graphite: #18242d;
  --steel: #5f6f7a;
  --trace: #087985;
  --trace-soft: #e1f0f2;
  --attention: #9a5a00;
  --line: #d9e1e6;
  --line-strong: #b9c6ce;
  --focus: #006edb;
  --display: "Bahnschrift SemiCondensed", "Aptos Display", "Noto Sans SC", "Microsoft YaHei UI", sans-serif;
  --body: "Aptos", "Noto Sans SC", "Microsoft YaHei UI", system-ui, sans-serif;
  --data: "IBM Plex Mono", "SFMono-Regular", "Cascadia Code", Consolas, monospace;
  font-family: var(--body);
  font-synthesis: none;
}

* { box-sizing: border-box; }
html { min-width: 320px; min-height: 100%; scroll-behavior: smooth; background: var(--canvas); }
body { min-width: 320px; min-height: 100vh; margin: 0; color: var(--graphite); background: var(--canvas); }
a { color: var(--trace); text-decoration-thickness: 1px; text-underline-offset: .2em; }
a:hover { text-decoration-thickness: 2px; }
a:focus-visible, summary:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }

.skip-link { position: fixed; z-index: 100; top: .75rem; left: .75rem; padding: .7rem 1rem; color: #fff; background: var(--graphite); transform: translateY(-180%); }
.skip-link:focus { transform: translateY(0); }
.product-bar { position: sticky; z-index: 20; top: 0; display: grid; min-height: 52px; grid-template-columns: auto minmax(0, 1fr) auto; align-items: stretch; color: #dce5e9; background: var(--graphite); border-bottom: 1px solid #2b3943; }
.brand { display: grid; grid-template-columns: 58px auto; align-items: center; color: #fff; text-decoration: none; }
.brand-mark { display: grid; height: 100%; place-items: center; background: #0b1117; }
.brand-octopus { width: 30px; height: 30px; overflow: visible; color: #5cc6cf; }
.brand-name { padding-inline: 1rem; font: 640 .94rem/1 var(--display); white-space: nowrap; }
.publication { align-self: center; color: #93a3ad; font: .66rem/1 var(--data); letter-spacing: .12em; text-transform: uppercase; }
.back-to-cockpit { display: flex; min-height: 44px; align-items: center; gap: .55rem; padding-inline: 1.1rem; color: #dce5e9; font-size: .78rem; text-decoration: none; }
.back-to-cockpit:hover { color: #fff; background: rgb(255 255 255 / 8%); }
.back-to-cockpit span { font-family: var(--data); }

.mobile-index { display: none; margin: 1rem; border: 1px solid var(--line-strong); background: var(--instrument); }
.mobile-index summary { display: flex; min-height: 48px; align-items: center; justify-content: space-between; padding: 0 1rem; color: var(--graphite); cursor: pointer; font-weight: 650; }
.mobile-index summary::after { content: "+"; color: var(--trace); font: 700 1rem/1 var(--data); }
.mobile-index[open] summary::after { content: "−"; }
.mobile-index nav { max-height: 65vh; overflow: auto; border-top: 1px solid var(--line); }

.handbook-layout { display: grid; width: min(1440px, 100%); min-height: calc(100vh - 52px); grid-template-columns: 280px minmax(0, 1fr); margin: 0 auto; background: var(--workspace); border-inline: 1px solid var(--line); }
.journey-rail { position: sticky; top: 52px; height: calc(100vh - 52px); overflow-y: auto; padding: 1.65rem 1.15rem 2rem; border-right: 1px solid var(--line-strong); background: var(--instrument); }
.rail-heading { margin: 0 0 1rem .7rem; color: var(--steel); font: 650 .64rem/1 var(--data); letter-spacing: .14em; text-transform: uppercase; }
.index-link, .review-link { display: flex; min-height: 42px; align-items: center; gap: .7rem; padding: .6rem .7rem; color: var(--steel); font-size: .8rem; text-decoration: none; }
.index-link[aria-current="page"], .review-link[aria-current="page"] { color: var(--trace); background: var(--trace-soft); }
.index-link span, .review-link span { font: 650 .62rem/1 var(--data); letter-spacing: .08em; }
.journey-list { position: relative; display: grid; gap: 0; margin: .35rem 0 1.2rem; padding: 0; list-style: none; }
.journey-list::before { position: absolute; top: 21px; bottom: 21px; left: 24px; width: 1px; content: ""; background: var(--line-strong); }
.journey-list li { position: relative; }
.journey-list a { display: grid; min-height: 43px; grid-template-columns: 34px minmax(0, 1fr); align-items: center; gap: .55rem; padding: .35rem .7rem; color: var(--steel); font-size: .78rem; line-height: 1.35; text-decoration: none; }
.journey-list a:hover { color: var(--graphite); background: var(--canvas); }
.journey-list .step { z-index: 1; display: grid; width: 25px; height: 25px; place-items: center; border: 1px solid var(--line-strong); border-radius: 50%; color: var(--steel); background: var(--instrument); font: 600 .57rem/1 var(--data); }
.journey-list li[data-active="true"] a { color: var(--graphite); background: var(--trace-soft); }
.journey-list li[data-active="true"] .step { border-color: var(--trace); color: #fff; background: var(--trace); box-shadow: 0 0 0 4px var(--instrument); }
.rail-divider { height: 1px; margin: 1rem .7rem .65rem; background: var(--line); }

.document-shell { min-width: 0; padding: clamp(2rem, 5vw, 4.75rem) clamp(1.25rem, 5vw, 5rem) 4rem; }
.document-header { max-width: 940px; padding-bottom: clamp(1.8rem, 4vw, 3rem); border-bottom: 2px solid var(--graphite); }
.document-position { margin: 0 0 1rem; color: var(--trace); font: 650 .68rem/1 var(--data); letter-spacing: .13em; text-transform: uppercase; }
.document-header h1 { max-width: 19em; margin: 0; font: 590 clamp(2.25rem, 5.8vw, 4.9rem)/.98 var(--display); letter-spacing: -.045em; }
.document-source { margin: 1.3rem 0 0; color: var(--steel); font: .67rem/1.5 var(--data); }

.document-grid { display: grid; max-width: 1120px; grid-template-columns: minmax(0, 760px) 210px; gap: clamp(2.5rem, 6vw, 5.5rem); align-items: start; }
.handbook-article { min-width: 0; padding-top: 2.35rem; color: var(--graphite); font-size: 1rem; line-height: 1.78; }
.handbook-article > :first-child { margin-top: 0; }
.handbook-article h2, .handbook-article h3, .handbook-article h4 { scroll-margin-top: 72px; color: var(--graphite); font-family: var(--display); }
.handbook-article h2 { margin: 3.3rem 0 1rem; padding-top: .25rem; font-size: clamp(1.45rem, 2.5vw, 2rem); font-weight: 620; line-height: 1.2; letter-spacing: -.02em; }
.handbook-article h2.continuation-heading { margin-bottom: 0; padding: 1rem 1.2rem .5rem; border-left: 4px solid var(--trace); background: var(--trace-soft); }
.handbook-article h2.continuation-heading + ul { margin-top: 0; padding: .25rem 1.2rem 1rem 2.8rem; border-left: 4px solid var(--trace); background: var(--trace-soft); }
.handbook-article h3 { margin: 2.2rem 0 .7rem; font-size: 1.18rem; font-weight: 650; line-height: 1.35; }
.handbook-article h4 { margin: 1.8rem 0 .6rem; font-size: 1rem; }
.handbook-article p { margin: 0 0 1.15rem; }
.handbook-article ul, .handbook-article ol { margin: 0 0 1.4rem; padding-left: 1.45rem; }
.handbook-article li { margin: .38rem 0; padding-left: .25rem; }
.handbook-article li::marker { color: var(--trace); font-family: var(--data); }
.handbook-article strong { font-weight: 680; }
.handbook-article blockquote { margin: 1.8rem 0; padding: 1rem 1.25rem; border-left: 4px solid var(--trace); color: var(--steel); background: var(--trace-soft); }
.handbook-article blockquote > :last-child { margin-bottom: 0; }
.handbook-article code { padding: .12em .34em; color: var(--graphite); background: var(--canvas); font: .84em/1.5 var(--data); overflow-wrap: anywhere; }
.handbook-article pre { max-width: 100%; margin: 1.4rem 0; overflow: auto; padding: 1rem 1.1rem; border-left: 3px solid var(--trace); color: #dce5e9; background: var(--graphite); font: .8rem/1.7 var(--data); }
.handbook-article pre code { padding: 0; color: inherit; background: transparent; }
.handbook-article hr { height: 1px; margin: 2.4rem 0; border: 0; background: var(--line-strong); }
.table-scroll { max-width: 100%; margin: 1.5rem 0 1.8rem; overflow-x: auto; border: 1px solid var(--line-strong); background: var(--instrument); }
.table-scroll table { width: 100%; border-collapse: collapse; font-size: .88rem; line-height: 1.55; }
.table-scroll th, .table-scroll td { min-width: 8rem; padding: .75rem .85rem; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
.table-scroll th:last-child, .table-scroll td:last-child { border-right: 0; }
.table-scroll tr:last-child td { border-bottom: 0; }
.table-scroll th { color: var(--steel); background: var(--canvas); font: 650 .68rem/1.45 var(--data); letter-spacing: .04em; }

.page-outline { position: sticky; top: 80px; margin-top: 2.35rem; padding-left: 1rem; border-left: 1px solid var(--line-strong); }
.page-outline p { margin: 0 0 .8rem; color: var(--steel); font: 650 .62rem/1 var(--data); letter-spacing: .12em; text-transform: uppercase; }
.page-outline ul { display: grid; gap: .6rem; margin: 0; padding: 0; list-style: none; }
.page-outline a { display: block; color: var(--steel); font-size: .72rem; line-height: 1.35; text-decoration: none; }
.page-outline a:hover { color: var(--trace); }
.page-outline li[data-level="3"] { padding-left: .75rem; }

.chapter-navigation { display: grid; max-width: 940px; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1px; margin-top: 3.5rem; border: 1px solid var(--line-strong); background: var(--line-strong); }
.chapter-navigation a, .chapter-navigation span { display: grid; min-height: 92px; align-content: center; gap: .45rem; padding: 1rem 1.2rem; color: var(--graphite); background: var(--instrument); text-decoration: none; }
.chapter-navigation a:last-child { text-align: right; }
.chapter-navigation small { color: var(--steel); font: .61rem/1 var(--data); letter-spacing: .1em; text-transform: uppercase; }
.chapter-navigation strong { font-family: var(--display); font-size: 1rem; font-weight: 620; }
.chapter-navigation a:hover { box-shadow: inset 0 -3px var(--trace); }
.document-footer { max-width: 940px; margin-top: 2rem; color: var(--steel); font: .64rem/1.6 var(--data); }

@media (max-width: 1050px) {
  .document-grid { grid-template-columns: minmax(0, 1fr); }
  .page-outline { display: none; }
}

@media (max-width: 760px) {
  .publication, .brand-name { display: none; }
  .brand { grid-template-columns: 52px; }
  .back-to-cockpit { padding-inline: .8rem; }
  .back-to-cockpit strong { display: none; }
  .mobile-index { display: block; }
  .handbook-layout { display: block; min-height: auto; border-inline: 0; }
  .journey-rail { display: none; }
  .document-shell { padding-top: 1.3rem; }
  .document-header h1 { font-size: clamp(2.05rem, 11vw, 3.3rem); }
  .handbook-article { padding-top: 1.8rem; font-size: .96rem; }
  .handbook-article h2 { margin-top: 2.7rem; }
  .chapter-navigation { grid-template-columns: 1fr; }
  .chapter-navigation a:last-child { text-align: left; }
}

@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --canvas: #0d1217;
    --workspace: #121920;
    --instrument: #18212a;
    --graphite: #e7edf2;
    --steel: #9babb7;
    --trace: #54c8d3;
    --trace-soft: #18373c;
    --attention: #e2a84b;
    --line: #2b3943;
    --line-strong: #52636f;
    --focus: #72d7df;
  }
  .product-bar { color: #dce5e9; background: #080d11; }
  .brand-name, .brand { color: #fff; }
  .handbook-article pre { color: #dce5e9; background: #080d11; }
}

@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } }

@media (forced-colors: active) {
  :root { --canvas: Canvas; --workspace: Canvas; --instrument: Canvas; --graphite: CanvasText; --steel: CanvasText; --trace: LinkText; --trace-soft: Canvas; --line: CanvasText; --line-strong: CanvasText; --focus: Highlight; }
  .journey-list li[data-active="true"] .step { color: Canvas; background: CanvasText; }
}

@media print {
  .product-bar, .mobile-index, .journey-rail, .page-outline, .chapter-navigation { display: none; }
  .handbook-layout { display: block; border: 0; }
  .document-shell { padding: 0; }
  .document-header h1 { font-size: 2.4rem; }
  .handbook-article { font-size: 10pt; }
}
`.trimStart();

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function stripFrontmatter(source) {
  return source.replace(/^---\r?\n[\s\S]*?\r?\n---(?:\r?\n|$)/, "");
}

function outputName(file) {
  return file === INDEX_FILE ? "index.html" : file.replace(/\.md$/, ".html");
}

export function rewriteMarkdownHref(href) {
  if (!href || /^(?:[a-z][a-z\d+.-]*:|\/\/|#)/i.test(href)) return href;
  const match = href.match(/^([^?#]*?)([?#].*)?$/);
  if (!match || !match[1].endsWith(".md")) return href;
  const filename = match[1] === INDEX_FILE ? "index.html" : match[1].replace(/\.md$/, ".html");
  return `${filename}${match[2] ?? ""}`;
}

function slugger() {
  const occurrences = new Map();
  return (value) => {
    const base = value.normalize("NFKC").toLowerCase()
      .replace(/[^\p{Letter}\p{Number}\s-]/gu, "")
      .trim().replace(/[\s-]+/g, "-") || "section";
    const count = occurrences.get(base) ?? 0;
    occurrences.set(base, count + 1);
    return count === 0 ? base : `${base}-${count + 1}`;
  };
}

function createRenderer() {
  const markdown = new MarkdownIt({
    html: false,
    linkify: true,
    typographer: false,
  });
  const defaultLinkOpen = markdown.renderer.rules.link_open
    ?? ((tokens, index, options, environment, self) => self.renderToken(tokens, index, options));
  markdown.renderer.rules.link_open = (tokens, index, options, environment, self) => {
    const href = tokens[index].attrGet("href");
    if (href) tokens[index].attrSet("href", rewriteMarkdownHref(href));
    return defaultLinkOpen(tokens, index, options, environment, self);
  };
  markdown.renderer.rules.table_open = () => '<div class="table-scroll" tabindex="0"><table>\n';
  markdown.renderer.rules.table_close = () => "</table></div>\n";
  return markdown;
}

export function renderMarkdown(source) {
  const markdown = createRenderer();
  const tokens = markdown.parse(stripFrontmatter(source), {});
  const outline = [];
  const nextSlug = slugger();

  for (let index = 0; index < tokens.length; index += 1) {
    const token = tokens[index];
    if (token.type !== "heading_open") continue;
    const level = Number(token.tag.slice(1));
    const inline = tokens[index + 1];
    const title = inline?.type === "inline" ? inline.content : "";
    const id = nextSlug(title);
    token.attrSet("id", id);
    if (level === 2 && title === "下一步") token.attrSet("class", "continuation-heading");
    if (level === 2 || level === 3) outline.push({ id, level, title });
  }

  const h1Indexes = tokens.flatMap((token, index) => token.type === "heading_open" && token.tag === "h1" ? [index] : []);
  if (h1Indexes.length !== 1) throw new Error(`handbook document must contain exactly one H1; found ${h1Indexes.length}`);
  const firstHeadingIndex = h1Indexes[0];
  const title = tokens[firstHeadingIndex + 1]?.content?.trim();
  if (!title) throw new Error("handbook H1 must have a title");
  tokens.splice(firstHeadingIndex, 3);

  return { title, outline, html: markdown.renderer.render(tokens, markdown.options, {}) };
}

function chapterLabel(file) {
  if (file === INDEX_FILE) return "手册总览";
  if (file === REVIEW_FILE) return "产品设计 · Review";
  const position = JOURNEY_FILES.indexOf(file);
  return `使用旅程 · 第 ${position + 1} 步 / 共 ${JOURNEY_FILES.length} 步`;
}

function journeyNavigation(documents, currentFile) {
  const items = JOURNEY_FILES.map((file, index) => {
    const active = file === currentFile;
    return `<li${active ? ' data-active="true"' : ""}><a href="${outputName(file)}"${active ? ' aria-current="page"' : ""}><span class="step">${String(index).padStart(2, "0")}</span><span>${escapeHtml(documents.get(file).title)}</span></a></li>`;
  }).join("\n");
  const indexActive = currentFile === INDEX_FILE;
  const reviewActive = currentFile === REVIEW_FILE;
  return `<a class="index-link" href="index.html"${indexActive ? ' aria-current="page"' : ""}><span>↳</span>从这里了解整套旅程</a>
<ol class="journey-list">${items}</ol>
<div class="rail-divider"></div>
<a class="review-link" href="${outputName(REVIEW_FILE)}"${reviewActive ? ' aria-current="page"' : ""}><span>90</span>${escapeHtml(documents.get(REVIEW_FILE).title)}</a>`;
}

function pageOutline(outline) {
  if (outline.length === 0) return "";
  return `<aside class="page-outline" aria-label="本页内容"><p>本页内容</p><ul>${outline.map((entry) => `<li data-level="${entry.level}"><a href="#${escapeHtml(entry.id)}">${escapeHtml(entry.title)}</a></li>`).join("")}</ul></aside>`;
}

function adjacentNavigation(documents, currentFile) {
  const sequence = [INDEX_FILE, ...JOURNEY_FILES];
  const index = sequence.indexOf(currentFile);
  if (index < 0) {
    return `<nav class="chapter-navigation" aria-label="章节翻页"><a href="index.html"><small>返回</small><strong>${escapeHtml(documents.get(INDEX_FILE).title)}</strong></a><span aria-hidden="true"></span></nav>`;
  }
  const previous = sequence[index - 1];
  const next = sequence[index + 1];
  const previousHtml = previous
    ? `<a href="${outputName(previous)}"><small>上一章</small><strong>← ${escapeHtml(documents.get(previous).title)}</strong></a>`
    : '<span aria-hidden="true"></span>';
  const nextHtml = next
    ? `<a href="${outputName(next)}"><small>下一章</small><strong>${escapeHtml(documents.get(next).title)} →</strong></a>`
    : `<a href="index.html"><small>完成旅程</small><strong>返回手册总览 →</strong></a>`;
  return `<nav class="chapter-navigation" aria-label="章节翻页">${previousHtml}${nextHtml}</nav>`;
}

function pageHtml({ file, title, outline, html }, documents, revision) {
  const navigation = journeyNavigation(documents, file);
  const safeTitle = escapeHtml(title);
  const safeFile = escapeHtml(file);
  const safeRevision = escapeHtml(revision);
  const browserTitle = file === INDEX_FILE ? "OC Handbook · One Creator" : `${safeTitle} · OC Handbook`;
  return `<!doctype html>
<html lang="zh-CN" data-oc-handbook="1">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" content="#18242d">
  <meta name="description" content="OC 唯一用户使用手册：${safeTitle}">
  <meta name="oc-handbook-source" content="docs/handbook/${safeFile}">
  <meta name="oc-build-revision" content="${safeRevision}">
  ${file === REVIEW_FILE ? '<meta name="robots" content="noindex, nofollow">' : ""}
  <title>${browserTitle}</title>
  <link rel="stylesheet" href="handbook.css">
</head>
<body>
  <a class="skip-link" href="#handbook-content">跳到正文</a>
  <header class="product-bar">
    <a class="brand" href="/cockpit" aria-label="返回 ContextOctopus 工作台"><span class="brand-mark"><svg class="brand-octopus" viewBox="0 0 64 64" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M15 23a16 16.5 0 1 0 32 0a16 16.5 0 1 0-32 0zM22.3 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0zM34.7 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0z" /><path fill="none" stroke="currentColor" stroke-width="5.4" stroke-linecap="round" d="M19 31C15 38 9 40 5.5 35M43 30C47 35 54.5 33.5 56 25.5M24 35C23 43 18 48 11.5 48M38 35C39 43 44 48 50.5 48M29 36C29 44 27.5 50 22.5 54.5M33 36C33 44 34.5 50 39.5 54.5" /><circle cx="56.5" cy="19" r="4" fill="#ff6652" /></svg></span><strong class="brand-name">ContextOctopus</strong></a>
    <span class="publication">Handbook · 产品使用手册</span>
    <a class="back-to-cockpit" href="/cockpit"><strong>回到 Cockpit</strong><span aria-hidden="true">↗</span></a>
  </header>
  <details class="mobile-index">
    <summary>使用旅程目录</summary>
    <nav aria-label="手册目录">${navigation}</nav>
  </details>
  <div class="handbook-layout">
    <aside class="journey-rail"><p class="rail-heading">唯一使用旅程</p><nav aria-label="手册目录">${navigation}</nav></aside>
    <main class="document-shell" id="handbook-content">
      <header class="document-header">
        <p class="document-position">${escapeHtml(chapterLabel(file))}</p>
        <h1>${safeTitle}</h1>
        <p class="document-source">权威来源 · docs/handbook/${safeFile}</p>
      </header>
      <div class="document-grid">
        <article class="handbook-article">${html}</article>
        ${pageOutline(outline)}
      </div>
      ${adjacentNavigation(documents, file)}
      <footer class="document-footer">本页由唯一权威目录 docs/handbook 构建；页面与源文档不形成两份事实。 · ${safeRevision}</footer>
    </main>
  </div>
</body>
</html>
`;
}

function validateGeneratedPages(pages) {
  for (const [file, contents] of pages) {
    const knownIds = new Set([...contents.matchAll(/\sid="([^"]+)"/g)].map((match) => match[1]));
    for (const match of contents.matchAll(/<a\s[^>]*href="([^"]+)"/g)) {
      const href = match[1].replaceAll("&amp;", "&");
      if (/^(?:[a-z][a-z\d+.-]*:|\/\/|\/)/i.test(href)) continue;
      const [path, fragment] = href.split("#", 2);
      if (path.endsWith(".md")) throw new Error(`${file} still links to Markdown source: ${href}`);
      const targetFile = path || file;
      const target = pages.get(targetFile);
      if (!target) throw new Error(`${file} links to missing handbook page: ${href}`);
      if (fragment) {
        const targetIds = targetFile === file
          ? knownIds
          : new Set([...target.matchAll(/\sid="([^"]+)"/g)].map((entry) => entry[1]));
        if (!targetIds.has(decodeURIComponent(fragment))) {
          throw new Error(`${file} links to missing handbook section: ${href}`);
        }
      }
    }
  }
}

export async function buildHandbook({
  sourceDir = process.env.OC_HANDBOOK_SOURCE_DIR || DEFAULT_SOURCE_DIR,
  outputDir = process.env.OC_HANDBOOK_OUTPUT_DIR || DEFAULT_OUTPUT_DIR,
  revision = process.env.VITE_BUILD_REVISION || "local",
} = {}) {
  const files = (await readdir(sourceDir)).filter((file) => file.endsWith(".md")).sort();
  const missing = EXPECTED_FILES.filter((file) => !files.includes(file));
  const unexpected = files.filter((file) => !EXPECTED_FILES.includes(file));
  if (missing.length || unexpected.length) {
    throw new Error(`handbook source set mismatch; missing=[${missing.join(", ")}], unexpected=[${unexpected.join(", ")}]`);
  }

  const documents = new Map();
  for (const file of EXPECTED_FILES) {
    const source = await readFile(resolve(sourceDir, file), "utf8");
    const rendered = renderMarkdown(source);
    documents.set(file, { file, source, ...rendered });
  }

  await rm(outputDir, { recursive: true, force: true });
  await mkdir(outputDir, { recursive: true });
  await writeFile(resolve(outputDir, "handbook.css"), stylesheet, "utf8");

  const manifest = [];
  const pages = new Map();
  for (const file of EXPECTED_FILES) {
    const document = documents.get(file);
    const output = outputName(file);
    const contents = pageHtml(document, documents, revision);
    pages.set(output, contents);
    await writeFile(resolve(outputDir, output), contents, "utf8");
    manifest.push({
      source: `docs/handbook/${file}`,
      output: `/handbook/${output}`,
      title: document.title,
      sha256: createHash("sha256").update(document.source).digest("hex"),
    });
  }
  validateGeneratedPages(pages);
  await writeFile(resolve(outputDir, "manifest.json"), `${JSON.stringify({ revision, documents: manifest }, null, 2)}\n`, "utf8");
  return { sourceDir, outputDir, documents: manifest };
}

const invokedAsScript = process.argv[1]
  && pathToFileURL(resolve(process.argv[1])).href === import.meta.url;
if (invokedAsScript) {
  const result = await buildHandbook();
  process.stdout.write(`Built ${result.documents.length} handbook pages from ${result.sourceDir} into ${result.outputDir}\n`);
}

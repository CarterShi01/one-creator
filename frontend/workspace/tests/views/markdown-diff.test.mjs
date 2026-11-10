import assert from "node:assert/strict";
import test from "node:test";

import { safeHref, tokenizeInline, tokenizeMarkdown } from "../../src/ui/patterns/markdown-tokens.ts";
import { diffStats, lineDiff } from "../../src/ui/patterns/line-diff.ts";

function flatten(tokens) {
  return tokens.map((token) => token.type === "text" || token.type === "code" ? token.text : flatten(token.children)).join("");
}

test("raw HTML and script stay text; unsafe links are not links", () => {
  const blocks = tokenizeMarkdown("<script>alert(1)</script>\n\n[x](javascript:alert(1)) [y](https://ok.test) [z](data:text/html,1) [w](//evil.test)");
  assert.deepEqual(blocks[0], { type: "paragraph", children: [{ type: "text", text: "<script>alert(1)</script>" }] });
  const links = blocks[1].children.filter((token) => token.type === "link");
  assert.deepEqual(links.map((link) => link.href), ["https://ok.test"]);
  assert.match(flatten(blocks[1].children), /\[x\]\(javascript:alert\(1\)\)/);
  assert.equal(safeHref("JavaScript:alert(1)"), null);
  assert.equal(safeHref("java\tscript:x"), null);
  assert.equal(safeHref("mailto:a@b.c"), "mailto:a@b.c");
  assert.equal(safeHref("../notes/a.md"), "../notes/a.md");
});

test("the Markdown subset covers headings, lists, code, emphasis and front matter", () => {
  const blocks = tokenizeMarkdown("---\ntitle: Demo\n---\n# Title\n\n- a **b**\n- `c`\n\n1. one\n2. two\n\n```js\nconst x = '<b>';\n```\n\n> quoted *text*\n\n---\n");
  assert.deepEqual(blocks.map((block) => block.type), ["frontmatter", "heading", "list", "list", "code", "quote", "rule"]);
  assert.equal(blocks[0].text, "title: Demo");
  assert.equal(blocks[1].level, 1);
  assert.equal(blocks[2].ordered, false);
  assert.deepEqual(blocks[2].items[0], [{ type: "text", text: "a " }, { type: "strong", children: [{ type: "text", text: "b" }] }]);
  assert.equal(blocks[3].ordered, true);
  assert.deepEqual(blocks[4], { type: "code", lang: "js", text: "const x = '<b>';" });
  assert.deepEqual(tokenizeInline("*em* and `x`"), [{ type: "em", children: [{ type: "text", text: "em" }] }, { type: "text", text: " and " }, { type: "code", text: "x" }]);
});

test("lineDiff finds the minimal line changes", () => {
  const diff = lineDiff("a\nb\nc\nd\n", "a\nc\nx\nd\n");
  assert.deepEqual(diff.map((line) => `${line.kind[0]}${line.text}`), ["sa", "rb", "sc", "ax", "sd"]);
  assert.deepEqual(diffStats(diff), { added: 1, removed: 1 });
  assert.deepEqual(lineDiff("", "x").map((line) => line.kind), ["add"]);
  assert.deepEqual(lineDiff("same", "same").map((line) => line.kind), ["same"]);
  assert.equal(diff.find((line) => line.text === "x").after, 3);
});

test("lineDiff stays bounded on large inputs", () => {
  const before = Array.from({ length: 3000 }, (_, index) => `old ${index}`).join("\n");
  const after = Array.from({ length: 3000 }, (_, index) => `new ${index}`).join("\n");
  const diff = lineDiff(before, after, 1000);
  assert.deepEqual(diffStats(diff), { added: 3000, removed: 3000 });
});

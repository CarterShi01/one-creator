import assert from "node:assert/strict";
import { cp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import test from "node:test";
import { buildHandbook, DEFAULT_SOURCE_DIR, renderMarkdown, rewriteMarkdownHref } from "./build-handbook.mjs";

test("rewrites only relative Markdown document links", () => {
  assert.equal(rewriteMarkdownHref("README.md"), "index.html");
  assert.equal(rewriteMarkdownHref("06-daily-loop.md#下一步"), "06-daily-loop.html#下一步");
  assert.equal(rewriteMarkdownHref("04-project.md?from=today#开始"), "04-project.html?from=today#开始");
  assert.equal(rewriteMarkdownHref("#下一步"), "#下一步");
  assert.equal(rewriteMarkdownHref("https://oc.enjoyapier.cloud/"), "https://oc.enjoyapier.cloud/");
});

test("renders Markdown without executing raw HTML and requires one H1", () => {
  const rendered = renderMarkdown("# 安全手册\n\n<script>alert('x')</script>\n\n## 下一步\n\n- 继续");
  assert.equal(rendered.title, "安全手册");
  assert.match(rendered.html, /&lt;script&gt;/);
  assert.doesNotMatch(rendered.html, /<script>/);
  assert.match(rendered.html, /class="continuation-heading"/);
  assert.throws(() => renderMarkdown("没有标题"), /exactly one H1/);
  assert.throws(() => renderMarkdown("# 一\n\n# 二"), /exactly one H1/);
});

test("builds the complete authoritative handbook as linked static HTML", async (context) => {
  const temporary = resolve("output", "handbook-tests", `complete-${process.pid}`);
  await mkdir(temporary, { recursive: true });
  context.after(async () => rm(temporary, { recursive: true, force: true }));
  const outputDir = resolve(temporary, "output");
  const result = await buildHandbook({ outputDir, revision: "handbook-test-r1" });
  assert.equal(result.documents.length, 18);

  const files = await readdir(outputDir);
  assert.equal(files.filter((file) => file.endsWith(".html")).length, 18);
  assert.equal(files.some((file) => file.endsWith(".md")), false);
  assert.ok(files.includes("index.html"));
  assert.ok(files.includes("handbook.css"));
  assert.ok(files.includes("manifest.json"));

  const index = await readFile(resolve(outputDir, "index.html"), "utf8");
  const daily = await readFile(resolve(outputDir, "06-daily-loop.html"), "utf8");
  const review = await readFile(resolve(outputDir, "90-product-review.html"), "utf8");
  assert.match(index, /<html lang="zh-CN" data-oc-handbook="1">/);
  assert.match(index, /<h1>OC Handbook<\/h1>/);
  assert.doesNotMatch(index, /status: normative/);
  assert.doesNotMatch(index, /href="[^"]+\.md/);
  assert.match(daily, /<h1>每天从“今天”开始<\/h1>/);
  assert.match(daily, /<h2 id="下一步" class="continuation-heading">下一步<\/h2>/);
  assert.match(daily, /href="05-choose-a-work-mode\.html"/);
  assert.match(daily, /name="oc-build-revision" content="handbook-test-r1"/);
  assert.match(review, /name="robots" content="noindex, nofollow"/);

  const manifest = JSON.parse(await readFile(resolve(outputDir, "manifest.json"), "utf8"));
  assert.equal(manifest.revision, "handbook-test-r1");
  assert.equal(manifest.documents.length, 18);
  assert.ok(manifest.documents.every((document) => /^[a-f0-9]{64}$/.test(document.sha256)));
});

test("fails the build when an authoritative chapter links to a missing page", async (context) => {
  const temporary = resolve("output", "handbook-tests", `broken-${process.pid}`);
  await mkdir(temporary, { recursive: true });
  context.after(async () => rm(temporary, { recursive: true, force: true }));
  const sourceDir = resolve(temporary, "source");
  await cp(DEFAULT_SOURCE_DIR, sourceDir, { recursive: true });
  const chapter = resolve(sourceDir, "00-start-here.md");
  const contents = await readFile(chapter, "utf8");
  await writeFile(chapter, `${contents}\n[断裂入口](missing.md)\n`, "utf8");
  await assert.rejects(
    buildHandbook({ sourceDir, outputDir: resolve(temporary, "output") }),
    /missing handbook page/,
  );
});

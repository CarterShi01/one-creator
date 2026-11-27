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
  assert.equal(files.includes("90-product-review.html"), false);
  assert.equal(files.some((file) => file.endsWith(".md")), false);
  assert.ok(files.includes("index.html"));
  assert.ok(files.includes("16-private-cloud.html"));
  assert.ok(files.includes("handbook.css"));
  assert.ok(files.includes("manifest.json"));

  const index = await readFile(resolve(outputDir, "index.html"), "utf8");
  const daily = await readFile(resolve(outputDir, "06-daily-loop.html"), "utf8");
  const privateCloud = await readFile(resolve(outputDir, "16-private-cloud.html"), "utf8");
  assert.match(index, /<html lang="zh-CN" data-oc-handbook="1">/);
  assert.match(index, /<h1>OC Handbook<\/h1>/);
  assert.doesNotMatch(index, /status: normative/);
  assert.doesNotMatch(index, /href="[^"]+\.md/);
  assert.match(daily, /<h1>自动化：中控、消息与执行<\/h1>/);
  assert.match(daily, /<h2 id="下一步" class="continuation-heading">下一步<\/h2>/);
  assert.match(daily, /href="07-plan-and-track-work\.html"/);
  assert.match(daily, /name="oc-build-revision" content="handbook-test-r1"/);
  assert.doesNotMatch(index, /90-product-review|产品设计 · Review/);
  assert.match(index, /href="16-private-cloud\.html"/);
  assert.match(privateCloud, /<h1>在自己的云机器运行 OC<\/h1>/);
  assert.match(privateCloud, /不是本机 Agent 托管/);
  assert.match(privateCloud, /href="13-recovery\.html#/);
  assert.doesNotMatch(privateCloud, /href="[^"]+\.md/);

  const manifest = JSON.parse(await readFile(resolve(outputDir, "manifest.json"), "utf8"));
  assert.equal(manifest.revision, "handbook-test-r1");
  assert.equal(manifest.documents.length, 18);
  assert.equal(manifest.documents.find((document) =>
    document.source === "docs/handbook/16-private-cloud.md")?.output, "/handbook/16-private-cloud.html");
  assert.ok(manifest.documents.every((document) => /^[a-f0-9]{64}$/.test(document.sha256)));
  assert.deepEqual(manifest.documents.map((document) => document.output), result.documents.map((document) => document.output));

  const helpSource = await readFile(resolve(DEFAULT_SOURCE_DIR, "../../frontend/workspace/src/app/handbook.ts"), "utf8");
  const chapters = [...helpSource.matchAll(/file: "([^"]+)", title: "([^"]+)"/g)];
  assert.ok(chapters.length > 0);
  for (const [, file, title] of chapters) {
    const document = manifest.documents.find((entry) => entry.output === `/handbook/${file}`);
    assert.ok(document, `help target must be published: ${file}`);
    assert.equal(document.title, title, `help title must match the handbook: ${file}`);
  }
});

test("keeps an exact current-journey source set without a product-review escape hatch", async (context) => {
  const temporary = resolve("output", "handbook-tests", `source-set-${process.pid}`);
  await mkdir(temporary, { recursive: true });
  context.after(async () => rm(temporary, { recursive: true, force: true }));
  const sourceDir = resolve(temporary, "source");
  await cp(DEFAULT_SOURCE_DIR, sourceDir, { recursive: true });
  const chapter = resolve(sourceDir, "15-reference.md");
  const contents = await readFile(chapter, "utf8");
  await rm(chapter);
  await assert.rejects(buildHandbook({ sourceDir, outputDir: resolve(temporary, "output") }),
    /source set mismatch; missing=\[15-reference\.md\]/);
  await writeFile(chapter, contents, "utf8");
  await writeFile(resolve(sourceDir, "90-product-review.md"), "# Not a user journey\n", "utf8");
  await assert.rejects(buildHandbook({ sourceDir, outputDir: resolve(temporary, "output") }),
    /unexpected=\[90-product-review\.md\]/);
});

test("validates linked sections even when the document link carries a query", async (context) => {
  const temporary = resolve("output", "handbook-tests", `sections-${process.pid}`);
  await mkdir(temporary, { recursive: true });
  context.after(async () => rm(temporary, { recursive: true, force: true }));
  const sourceDir = resolve(temporary, "source");
  await cp(DEFAULT_SOURCE_DIR, sourceDir, { recursive: true });
  const chapter = resolve(sourceDir, "00-start-here.md");
  const contents = await readFile(chapter, "utf8");
  await writeFile(chapter, `${contents}\n[继续](04-project.md?from=start#下一步)\n`, "utf8");
  const { outputDir } = await buildHandbook({ sourceDir, outputDir: resolve(temporary, "output") });
  assert.ok((await readFile(resolve(outputDir, "00-start-here.html"), "utf8"))
    .includes(`href="04-project.html?from=start#${encodeURIComponent("下一步")}"`));
  await writeFile(chapter, `${contents}\n[断裂章节](04-project.md?from=start#missing-section)\n`, "utf8");
  await assert.rejects(buildHandbook({ sourceDir, outputDir }), /missing handbook section/);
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

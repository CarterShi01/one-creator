import { expect, test } from "@playwright/test";
import { mockM6KnowledgeSystemApi, mockProbeApi } from "./fixtures";

test("Desk semantic search is explicit, preserves scope and opens the original file", async ({ page }) => {
  await mockProbeApi(page);
  await mockM6KnowledgeSystemApi(page);
  let searches = 0;
  await page.route("**/api/desk/search?*", (route) => {
    searches++;
    expect(new URL(route.request().url()).searchParams.get("path")).toBe("");
    return route.fulfill({ json: { query: "topic", mode: "semantic", count: 1, hits: [
      { ref: "desk://alice/inbox/brief.txt", name: "brief.txt", path: "inbox/brief.txt", snippet: "匹配正文片段", score: 0.8 },
    ] } });
  });
  await page.goto("/?v=memory");
  await page.getByRole("searchbox").fill("topic");
  await page.getByRole("button", { name: "语义", exact: true }).click();
  expect(searches).toBe(0);
  await page.getByRole("button", { name: "搜索", exact: true }).click();
  await page.getByRole("button", { name: /brief.txt.*0.800/ }).click();
  await expect(page.locator("#files-title pre")).toContainText("Desk 原文");
  expect(searches).toBe(1);
});

test("Memory semantic search shows unavailable without local fallback", async ({ page }) => {
  await mockProbeApi(page);
  await mockM6KnowledgeSystemApi(page);
  let searches = 0;
  await page.route("**/api/memory/search?*", (route) => {
    searches++;
    return route.fulfill({ status: 503, json: { error: "source_unavailable", detail: "正文服务暂不可用，请检查服务配置与就绪状态。" } });
  });
  await page.goto("/?v=memory&memory_view=long-term");
  await page.getByRole("button", { name: "语义", exact: true }).click();
  await page.getByRole("searchbox").fill("topic");
  expect(searches).toBe(0);
  await page.getByRole("button", { name: "搜索", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("正文服务暂不可用");
  expect(searches).toBe(1);
});

test("Memory search Task and project-context hits read through their original owners", async ({ page }) => {
  await mockProbeApi(page);
  await mockM6KnowledgeSystemApi(page);
  const taskRef = "memory://project/algorithm_practice/tasks/7/context/notes.md";
  const projectRef = "project://algorithm_practice/context/memory/extra.md";
  const reads: string[] = [];
  await page.route("**/api/memory/search?*", (route) => route.fulfill({ json: {
    query: "topic", mode: "semantic", count: 2, hits: [
      { ref: taskRef, name: "notes.md", snippet: "执行记录", score: 0.9, scope: "task" },
      { ref: projectRef, name: "extra.md", snippet: "项目上下文", score: 0.8, scope: "project-context" },
    ],
  } }));
  await page.route("**/api/memory/read?*", (route) => {
    reads.push(new URL(route.request().url()).searchParams.get("ref")!);
    return route.fulfill({ json: { ref: taskRef, content: "Task owner 原文", truncated: false } });
  });
  await page.route("**/api/projects/algorithm_practice/documents/read?*", (route) => {
    reads.push(new URL(route.request().url()).searchParams.get("ref")!);
    return route.fulfill({ json: { ref: projectRef, content: "Project owner 原文", truncated: false } });
  });
  await page.goto("/?v=memory&memory_view=long-term");
  await page.getByRole("button", { name: "语义", exact: true }).click();
  await page.getByRole("searchbox").fill("topic");
  await page.getByRole("button", { name: "搜索", exact: true }).click();
  await expect(page.getByRole("button", { name: /notes.md.*0.900/ })).toBeVisible();
  expect(reads).toEqual([]);
  await page.getByRole("button", { name: /notes.md.*0.900/ }).click();
  await expect(page.locator("#knowledge-title pre")).toHaveText("Task owner 原文");
  await page.getByRole("button", { name: /extra.md.*0.800/ }).click();
  await expect(page.locator("#knowledge-title pre")).toHaveText("Project owner 原文");
  expect(reads).toEqual([taskRef, projectRef]);
});

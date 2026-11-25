import { expect, test, type Page } from "@playwright/test";
import { mockM6TodayApi, mockProbeApi } from "./fixtures";

const entry = (path: string, kind: "dir" | "file", area: string, editable: boolean, size: number | null = null) => ({
  name: path.split("/").at(-1), path, kind, size, modified_at: "2026-11-10T08:00:00Z", editable, area,
});

const trees: Record<string, unknown[]> = {
  "": [entry("projects", "dir", "projects", true), entry("team", "dir", "team", false), entry("work", "dir", "work", false)],
  projects: [entry("projects/demo", "dir", "projects", true)],
  "projects/demo": [entry("projects/demo/project.md", "file", "projects", false, 40), entry("projects/demo/notes", "dir", "projects", true)],
  "projects/demo/notes": [entry("projects/demo/notes/a.md", "file", "projects", true, 64)],
  team: [entry("team/architect", "dir", "team", false)],
  work: [entry("work/42", "dir", "work", false)],
};

async function mockSpace(page: Page, localPath: string | null = null) {
  await page.route((url) => url.pathname === "/v1/space/tree", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const entries = trees[path];
    return entries ? route.fulfill({ json: { path, local_path: localPath, entries } }) : route.fulfill({ status: 404, json: { detail: "not found" } });
  });
  await page.route((url) => url.pathname === "/v1/space/file", (route) => route.fulfill({ json: {
    path: "projects/demo/notes/a.md", area: "projects", editable: true, media_type: "text/markdown", etag: "e1", size: 64,
    text: "# 笔记\n\n<script>window.__xss = true</script> [bad](javascript:alert(1)) **重点**",
  } }));
  await page.route((url) => url.pathname === "/v1/space/history", (route) => route.fulfill({ json: { next_cursor: null, entries: [
    { id: "h2", source: "files", at: "2026-11-10T08:00:00Z", actor: "founder", op: "write", path: "projects/demo/notes/a.md", size: 64, before: "a", after: "b" },
    { id: "t1", source: "team", at: "2026-11-09T08:00:00Z", actor: "founder", op: "commit", path: "team/architect/ROLE.md", size: null, before: null, after: null, revision: 7 },
  ] } }));
}

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page);
  await mockM6TodayApi(page);
});

test("主机 › 文件 browses the space folder, renders Markdown safely and marks team/work read-only", async ({ page }) => {
  await mockSpace(page);
  await page.goto("/cockpit?v=system&system=files");
  await expect(page.getByRole("heading", { level: 1, name: "文件" })).toBeVisible();
  // Folders on the left (folders only), the folder's contents in the middle, as in the system file managers.
  const tree = page.getByRole("tree", { name: "文件夹" });
  await expect(tree.getByRole("treeitem", { name: /^projects/ })).toBeVisible();
  await expect(tree.getByRole("treeitem", { name: /^team/ })).toContainText("只读");
  await expect(page.getByRole("table", { name: "文件夹内容" })).toContainText("projects");
  await expect(page.getByRole("button", { name: "在文件管理器中打开" })).toHaveCount(0);
  await page.goto("/cockpit?v=system&system=files&path=projects%2Fdemo%2Fnotes%2Fa.md");
  await expect(page.getByRole("navigation", { name: "当前路径" })).toContainText("a.md");
  await expect(page.getByRole("heading", { name: "笔记" })).toBeVisible();
  expect(await page.evaluate(() => (window as typeof window & { __xss?: boolean }).__xss)).toBeUndefined();
  await expect(page.locator(".oc-files-document a[href^='javascript:']")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "编辑" })).toBeVisible();
  await expect(page.getByRole("link", { name: "打开团队 →" })).toHaveAttribute("href", "/cockpit?v=team");
  await page.goto("/cockpit?v=system&system=files&path=work");
  await expect(page.getByText("工作记录只读")).toBeVisible();
});

test("主机 › 文件 stays readable at phone width", async ({ page }) => {
  await mockSpace(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/cockpit?v=system&system=files&path=projects%2Fdemo");
  await expect(page.getByRole("table")).toContainText("project.md");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

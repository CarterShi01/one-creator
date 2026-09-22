import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { basename, dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const output = resolve(root, "output/playwright/system");
const [mode = "contract", profile = "regression", value = "", status = "1"] = process.argv.slice(2);
const manifest = JSON.parse(readFileSync(resolve(root, "e2e/coverage-manifest.json"), "utf8"));

function below(path) {
  try {
    return readdirSync(path, { withFileTypes: true }).flatMap((entry) => {
      const target = resolve(path, entry.name);
      return entry.isDirectory() ? below(target) : [target];
    });
  } catch { return []; }
}

const timelines = below(resolve(output, "test-results"))
  // Playwright copies attachments under a hashed name. The source timeline in
  // the test result directory is the one authority for the Founder guide.
  .filter((path) => basename(path) === "timeline.json")
  .sort((a, b) => statSync(a).mtimeMs - statSync(b).mtimeMs)
  .flatMap((path) => {
    try { return [{ path, value: JSON.parse(readFileSync(path, "utf8")) }]; }
    catch { return []; }
  });

const missingCheckpoints = [];
for (const { value: timeline } of timelines) {
  const declared = manifest.journeys.find((item) => item.id === timeline.journey)?.cases ?? [];
  const observed = new Set((timeline.timeline ?? []).map((item) => item.case_id).filter(Boolean));
  for (const item of declared) {
    if (!observed.has(item.id)) missingCheckpoints.push({ journey: timeline.journey, caseId: item.id, title: item.title });
  }
}
const evidenceComplete = missingCheckpoints.length === 0;

const lines = [
  "# Cockpit Next Founder Experience Review",
  "",
  `- 自动 E2E：${status === "0" && evidenceComplete ? "通过" : "失败（先看失败证据，再决定是否继续体验 Review）"}`,
  `- 环境：${mode}`,
  `- 选择：${profile}${value ? ` ${value}` : ""}`,
  `- 生成时间：${new Date().toISOString()}`,
  "",
  "## Review 方法",
  "",
  "先确认下表仍对应当前 Cockpit 可见入口和当前 authority；若与当前产品不一致，标记为 E2E 漂移，禁止按已退役流程复做。然后按下表顺序在同一 Cockpit Next 候选环境重做可见操作。自动测试只裁决正确性；Founder 对每项填写 `符合 / 有摩擦 / 错误`，并记录一句原因。含一次性秘密的步骤不截图、不粘贴到本文件。",
  "",
];

for (const { path, value: timeline } of timelines) {
  lines.push(
    `## ${timeline.journey ?? "Unknown Journey"}`,
    "",
    `- 证据环境：${timeline.mode ?? "unknown"}`,
    `- 自动证据：[timeline.json](${relative(output, path)})`,
    "",
    "| Case | 自动可见结论 | Founder 要判断的问题 | 结论 | 备注 |",
    "|---|---|---|---|---|",
  );
  for (const item of timeline.timeline ?? []) {
    const safe = (input) => String(input ?? "").replaceAll("|", "\\|").replaceAll("\n", " ");
    lines.push(`| ${safe(item.case_id ?? item.step)} | ${safe(item.visible)} | ${safe(item.founder_review ?? "页面是否正确、合理且顺手")} |  |  |`);
  }
  for (const item of missingCheckpoints.filter((entry) => entry.journey === timeline.journey)) {
    lines.push(`| ${item.caseId} | 缺少独立自动 Checkpoint：${item.title} | 补齐自动证据后再进行 Founder 判断 | 错误 | 自动证据不完整 |`);
  }
  lines.push("");
}

if (!timelines.length) lines.push("本次没有产生 Journey timeline；请先根据测试报告处理环境或准入失败。", "");
lines.push("## Founder Acceptance Receipt", "", "- 总结结论：", "- 阻断发布的问题：", "- 可后续优化的摩擦：", "- Review 人：", "- Review 时间：", "");
mkdirSync(output, { recursive: true });
writeFileSync(resolve(output, "founder-review.md"), `${lines.join("\n")}\n`, "utf8");
process.stdout.write(`[system-e2e] Founder review guide: ${relative(root, resolve(output, "founder-review.md"))}\n`);
if (!evidenceComplete) {
  process.stderr.write(`[system-e2e] missing Founder checkpoints: ${missingCheckpoints.map((item) => `${item.journey}/${item.caseId}`).join(", ")}\n`);
  process.exitCode = 2;
}

import { loadSemanticCatalog } from "./semantic/catalog.js";
import { searchSemanticCatalog } from "./semantic/search.js";
import { toSemanticBundle } from "./semantic/to-prompt.js";

interface EvalCase {
  query: string;
  expected: string[];
}

const catalog = loadSemanticCatalog("founder");
const cases: EvalCase[] = [];
for (const card of catalog.cards) {
  cases.push({ query: card.id, expected: [card.id] });
  cases.push({ query: card.title, expected: [card.id] });
  for (const alias of (card.aliases ?? []).slice(0, 2)) {
    cases.push({ query: alias, expected: [card.id] });
  }
}
cases.push(
  { query: "Area 和 Goal 有什么区别?", expected: ["concept.goal.area", "concept.goal.goal"] },
  { query: "Project 和 Task 谁持有工作状态?", expected: ["concept.project.project", "concept.task.task"] },
  { query: "Task Hermes Card Run Attempt 的区别", expected: ["concept.task.task", "concept.task.hermes-card", "concept.task.run", "concept.task.attempt"] },
  { query: "Agent profile Engine Hand Machine 各是什么", expected: ["concept.team.agent", "concept.team.profile", "concept.team.engine", "concept.infra.hand", "concept.infra.machine"] },
  { query: "Memory runlog Artifact Record 正文在哪里", expected: ["concept.memory.memory", "concept.memory.runlog", "concept.memory.artifact", "concept.task.record"] },
  { query: "带我去项目页面", expected: ["surface.cockpit.projects", "action.ui.navigate"] },
  { query: "声明变更为什么需要确认", expected: ["action.intent.compile-change", "action.intent.confirm-change"] },
  { query: "Partner 能看什么", expected: ["trace.cockpit.partner-scope"] },
);

let passed = 0;
let maxPromptBytes = 0;
const failures: string[] = [];
for (const item of cases) {
  const result = searchSemanticCatalog(catalog, item.query, undefined, 6);
  const found = new Set(result.cards.map((card) => card.id));
  const missing = item.expected.filter((id) => !found.has(id));
  if (missing.length === 0) passed += 1;
  else failures.push(`${item.query} -> missing ${missing.join(", ")}; got ${[...found].join(", ")}`);
  maxPromptBytes = Math.max(maxPromptBytes, Buffer.byteLength(toSemanticBundle(result).prompt, "utf8"));
}

const partner = loadSemanticCatalog("partner");
if (partner.cards.some((card) => card.exposure === "private" || !card.audiences.includes("partner"))) {
  failures.push("Partner catalog contains a private or non-partner card");
}
if (maxPromptBytes > 6_000) failures.push(`semantic prompt exceeds 6000 bytes: ${maxPromptBytes}`);

const recall = passed / cases.length;
console.log(`semantic eval: ${passed}/${cases.length} recall@6=${(recall * 100).toFixed(1)}% max_prompt_bytes=${maxPromptBytes}`);
if (recall < 0.95 || failures.length > 0) {
  for (const failure of failures.slice(0, 20)) console.error(`FAIL ${failure}`);
  process.exit(1);
}
console.log("PASS semantic retrieval, prompt budget, and Partner isolation");
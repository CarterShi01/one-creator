import { readFileSync } from "node:fs";
import { project } from "./project.js";
import type { BrainSnapshot } from "../../contract/snapshot.js";
import type { CockpitSnapshot, Severity } from "../../contract/cockpit.js";

/**
 * 投影层冒烟测试 —— 不需要 bus、不需要私域,喂一份真实快照 JSON 即可跑。
 *
 * 用法:node --experimental-strip-types src/smoke.ts <snapshot.json>
 *
 * 盯住的是**契约不变式**,不是像素:
 * · read-model 必填字段齐全(前端 tsc 才不会在 M6 接上后炸)
 * · messages 按 severity desc 预排(§3 说后端预排)
 * · 投影不放大权限:快照里没有的正文,投影后也不能有
 */

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

let passed = 0;
const failures: string[] = [];

function check(name: string, cond: boolean): void {
  if (cond) passed += 1;
  else failures.push(name);
}

const file = process.argv[2];
if (!file) {
  console.error("用法:node --experimental-strip-types src/smoke.ts <snapshot.json>");
  process.exit(2);
}

const raw = JSON.parse(readFileSync(file, "utf8")) as BrainSnapshot;
const snap: CockpitSnapshot = project(raw, []);

check("generated_at 透传", snap.generated_at === raw.generated_at);
check("refreshed_by 是枚举值", ["dumper", "manual"].includes(snap.refreshed_by));
check("每个源都带 ok", Object.values(snap.sources).every((s) => typeof s.ok === "boolean"));
check("focus 三段齐全", typeof snap.focus.mainline === "string" && Array.isArray(snap.focus.weekly) && Array.isArray(snap.focus.notdoing));

check(
  "messages 已按 severity desc 预排",
  snap.messages.every((m, i) => i === 0 || RANK[snap.messages[i - 1].severity] >= RANK[m.severity]),
);
check("每条消息守四字段之必填两项", snap.messages.every((m) => m.id && m.summary && m.evidence_ref));
check(
  "消息 severity/group 都在枚举内",
  snap.messages.every(
    (m) =>
      ["critical", "high", "info", "ok"].includes(m.severity) &&
      ["decision", "digest", "workflow", "infra", "cost"].includes(m.group),
  ),
);

check(
  "项目卡字段齐全",
  snap.projects.every((g) =>
    g.projects.every(
      (p) =>
        p.slug &&
        typeof p.category === "string" &&
        ["t0", "t1", "t2"].includes(p.substrate) &&
        [p.running, p.blocked, p.ready].every((n) => Number.isInteger(n)),
    ),
  ),
);

check("团队 roles 是整数", Number.isInteger(snap.team.roles));

check(
  "基建 category 已归一为中文枚举",
  snap.infra.every((g) => ["机器", "硬件", "手", "机制", "账号"].includes(g.category)),
);
check(
  "能力原子两组字段同构",
  snap.infra.every((g) =>
    g.items.every(
      (i) =>
        i.name &&
        typeof i.presence === "boolean" &&
        ["ok", "red", "skip"].includes(i.health) &&
        typeof i.critical === "boolean",
    ),
  ),
);

// 安全不变式:投影不得放大权限。快照是 metadata-only,投影后同样不许出现正文/私域路径。
const serialized = JSON.stringify(snap);
check("不含私域绝对路径", !/\/home\/[a-z-]+\/|C:\\\\Users\\\\/.test(serialized));
check("不含疑似凭据字段", !/"(api[_-]?key|secret|token|password)"\s*:/i.test(serialized));

console.log(
  `projection smoke: ${passed} 过 · ${failures.length} 败` + (failures.length ? `\n  败:${failures.join("\n  败:")}` : ""),
);
console.log(
  `  消息 ${snap.messages.length} 条 · 项目 ${snap.projects.reduce((n, g) => n + g.projects.length, 0)} 个 · ` +
    `角色 ${snap.team.roles} · 基建 ${snap.infra.reduce((n, g) => n + g.items.length, 0)} 项 · 意图 ${snap.intents.length}`,
);

process.exit(failures.length ? 1 : 0);

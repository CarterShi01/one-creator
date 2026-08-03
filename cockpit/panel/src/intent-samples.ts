import { accept, type IntentRequest } from "./intents.js";

/**
 * 意图样本发生器 —— **跨语言契约测试的公网侧一半**。
 *
 * 背景(2026-07-26 踩过):公网侧自己发明了 `op:append` + `path` + `payload`,私域只认
 * `op:upsert` + `slug`/`scope` + `content`。两侧各测各的 → 公网自测全通、私域一条也应用不了。
 * **各测各的等于没测。**
 *
 * 所以本脚本把公网受理器**真实产出**的意图打到 stdout,由私域侧喂进
 * `dumper/intents.py::partition()` 跑一遍。全过才算两侧对齐;任何一条被私域拒,
 * 就是契约漂移,当场暴露。
 *
 * 用法:
 *   node dist/panel/src/intent-samples.js > samples.json
 *   python3 - <<'PY'   # 在 one-creator 里
 *   import json,sys; sys.path.insert(0,'dumper'); import intents
 *   ok, bad = intents.partition(json.load(open('samples.json')))
 *   print(len(ok), '过 ·', len(bad), '拒'); [print(' ✗', b) for b in bad]
 *   PY
 */

const CASES: { name: string; req: IntentRequest }[] = [
  {
    name: "memory · 最小合法",
    req: { target: "memory", slug: "one-creator", content: "bundle 按 version 判变,不按字节。" },
  },
  {
    name: "memory · 带标题",
    req: {
      target: "memory",
      slug: "monge-ai",
      title: "一条来自公网面板的记忆",
      content: "公网面板写的是提案,私域校验后才落盘。",
    },
  },
  {
    name: "memory · 显式 op/scope",
    req: { target: "memory", op: "upsert", scope: "project", slug: "one-creator", content: "显式填全字段。" },
  },
  {
    name: "team · 推荐(无 slug)",
    req: { target: "team", title: "建议给 frontend 加 skill", content: "frontend 角色缺 software-development。" },
  },
  {
    name: "team · 带 slug",
    req: { target: "team", slug: "one-creator", content: "建议 one-creator 项目上加一名 qa。" },
  },
];

const accepted = [];
for (const c of CASES) {
  const r = accept(c.req);
  if (!r.ok) {
    console.error(`公网受理器自己就拒了「${c.name}」:${r.reason}`);
    process.exit(1);
  }
  accepted.push(r.intent);
}

process.stdout.write(JSON.stringify(accepted, null, 2));

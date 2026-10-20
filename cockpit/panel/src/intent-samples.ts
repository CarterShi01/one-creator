import { accept, type IntentRequest } from "./intents.js";

/**
 * The intent sample generator, the public-side half of a cross-language
 * contract test.
 *
 * Background: the public side once invented its own shape while the
 * private side expected a different one — each side tested only itself,
 * so the public side's self-test passed while the private side applied
 * nothing at all. Testing each side in isolation is the same as testing neither.
 *
 * So this script prints the intents the public-side acceptor actually
 * produces to stdout, and the private side feeds them into its own
 * partition function. Every intent passing is the only proof the two
 * sides agree; any single one rejected is a contract drift, exposed on
 * the spot.
 *
 * Usage:
 *   node dist/panel/src/intent-samples.js > samples.json
 *   python3 - <<'PY'   # in one-creator
 *   import json,sys; sys.path.insert(0,'dumper'); import intents
 *   ok, bad = intents.partition(json.load(open('samples.json')))
 *   print(len(ok), 'passed ·', len(bad), 'rejected'); [print(' ✗', b) for b in bad]
 *   PY
 */

const CASES: { name: string; req: IntentRequest }[] = [
  {
    name: "resource · 最小合法",
    req: { target: "resource", slug: "one-creator", content: "bundle 按 version 判变,不按字节。" },
  },
  {
    name: "resource · 带标题",
    req: {
      target: "resource",
      slug: "monge-ai",
      title: "一条来自公网面板的资源",
      content: "公网面板写的是提案,私域校验后才落盘。",
    },
  },
  {
    name: "resource · 显式 op/scope",
    req: { target: "resource", op: "upsert", scope: "project", slug: "one-creator", content: "显式填全字段。" },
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

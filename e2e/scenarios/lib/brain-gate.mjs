/**
 * brain-gate.mjs — 一个**可掐断的真脑透传代理**,专为验证降级负例而生。
 *
 * ## 它存在的理由
 *
 * `design/cockpit-layout.md` 立了一条硬不变量:
 *   > **隧道断掉时报错,不回落到上一份快照。** 兜底看上去是善意("至少还能看到上次的"),
 *   > 但它让面板在隐蔽故障下**默默展示陈数据**……对一台用来做决策的面板而言,陈数据比报错危险。
 *
 * 这条不变量有**冷热两种形态**,只测冷的证不了它:
 *   · 冷:面板从没拿到过快照就断 → 报错(容易,把 `OC_BRAIN_URL` 指到死端口即可);
 *   · 热:**已经成功拿过一份**,之后大脑断了 → 仍须报错,**不许把手里那份端出来**。
 *     ← 真正危险的是这一种,而它需要一个「先通、后断」的大脑。
 *
 * 本代理就是那个大脑:默认原样转发给真脑;创建掐断标记文件后,一切请求立刻失败。
 * 不改被测系统一行代码 —— 只是把它连的那根线掐掉,这是纪律「被测系统零改动」的要求。
 *
 * 用法:
 *   node brain-gate.mjs --port 5455 --upstream http://100.80.85.62:8932 --flag /tmp/cut
 *   touch /tmp/cut     # ← 掐断
 *   rm /tmp/cut        # ← 恢复
 */
import { createServer } from "node:http";
import { existsSync } from "node:fs";

const args = process.argv.slice(2);
const opt = (n, d = "") => {
  const i = args.indexOf(`--${n}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : d;
};
const PORT = Number(opt("port", "5455"));
const UPSTREAM = opt("upstream", "http://100.80.85.62:8932").replace(/\/$/, "");
const FLAG = opt("flag", "/tmp/oc-brain-gate-cut");

createServer(async (req, res) => {
  if (existsSync(FLAG)) {
    // 掐断时**直接断连**,而不是回一个体面的 5xx —— 真的网络故障就长这样,
    // 回 5xx 会让被测方走上"上游明确告诉我它坏了"的分支,那是另一条路径。
    res.socket?.destroy();
    return;
  }
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const body = chunks.length ? Buffer.concat(chunks) : undefined;
  const headers = { ...req.headers };
  delete headers.host;
  delete headers["content-length"];
  try {
    const upstream = await fetch(`${UPSTREAM}${req.url}`, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : body,
    });
    const out = Buffer.from(await upstream.arrayBuffer());
    const passthrough = {};
    for (const [k, v] of upstream.headers.entries()) {
      // content-encoding/length 交给本层重算 —— fetch 已经解过压。
      if (k === "content-encoding" || k === "content-length" || k === "transfer-encoding") continue;
      passthrough[k] = v;
    }
    res.writeHead(upstream.status, passthrough);
    res.end(out);
  } catch (e) {
    res.socket?.destroy();
  }
}).listen(PORT, "127.0.0.1", () => console.error(`[brain-gate] :${PORT} → ${UPSTREAM} (flag ${FLAG})`));

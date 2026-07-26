import { execFile } from "node:child_process";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { isDev, tokenFrom, verify } from "../../shared/admission.js";

const run = promisify(execFile);

/**
 * team 资源服务(ADR-0064 一机两服务的第二个)。
 *
 * **和面板服务是两个进程、互不 import**。分开不是洁癖:
 * 面板服务的受众是创始人一双眼睛、内容是 metadata-only 的快照;
 * 本服务的受众是**任意机器上的手**、内容是 bundle 全文(skill/prompt/profile = 思维资产本身)。
 * 载体、受众、内容量级全不同,合并会把消毒边界糊掉 —— 这正是 0064 选两服务的理由。
 *
 * 它做的事只有一件:**把私域已经推到 bus 上的 bundle,带准入地分发出去**。
 *
 * 它**不做**的事(边界,别越):
 * · 不物化。materialize 引擎不出私域(ADR-0066 ④)——公网那份是派生物,不是声明源(0064)。
 *   第二个编译器 = 必然漂移。
 * · 不切子集。全量 bundle 下发(线 B 简报 §3.1);ADR-0050 的两阶段模型里,阶段一(全量物化)
 *   由 bundle 解包完成、阶段二(运行期门)只读 squad —— 子集化会让本地 enable 无米可炊。
 * · 不碰 team/core/*.yaml。治理在私域,一行都不改。
 *
 * 零运行时依赖(只用 node: 内置):公网机上少一个包就少一片供应链攻击面。
 */

const config = {
  port: Number(process.env.OC_TEAM_PORT ?? 8788),
  busDir: process.env.OC_BUS_DIR ?? "../oc-cockpit-bus",
  accessTokens: (process.env.OC_ACCESS_TOKENS ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),
};

const BRANCH = "bundles";
/** 手的名字只允许这个字符集 —— 它会被拼进 git 路径,不收窄就是注入面。 */
const HAND = /^[a-z0-9][a-z0-9._-]{0,63}$/;

async function git(args: string[]): Promise<string> {
  const { stdout } = await run("git", ["-c", "core.autocrlf=false", ...args], {
    cwd: resolve(config.busDir),
    maxBuffer: 64 << 20, // bundle 是二进制,给够
    encoding: "buffer",
  });
  return (stdout as unknown as Buffer).toString("utf8");
}

async function gitBinary(args: string[]): Promise<Buffer> {
  const { stdout } = await run("git", ["-c", "core.autocrlf=false", ...args], {
    cwd: resolve(config.busDir),
    maxBuffer: 64 << 20,
    encoding: "buffer",
  });
  return stdout as unknown as Buffer;
}

interface Manifest {
  version?: string;
  hand?: string;
  [k: string]: unknown;
}

async function fetchBundles(): Promise<void> {
  await git(["fetch", "origin", BRANCH]);
}

async function readManifest(hand: string): Promise<Manifest | null> {
  try {
    return JSON.parse(await git(["show", `origin/${BRANCH}:bundles/${hand}.manifest.json`])) as Manifest;
  } catch {
    return null;
  }
}

/** bus 上有哪些手的 bundle —— 只报名字与 version,不报内容。 */
async function listHands(): Promise<{ hand: string; version: string | null }[]> {
  let names: string[] = [];
  try {
    const out = await git(["ls-tree", "--name-only", `origin/${BRANCH}:bundles`]);
    names = out
      .split("\n")
      .map((s) => s.trim())
      .filter((s) => s.endsWith(".manifest.json"))
      .map((s) => s.replace(/\.manifest\.json$/, ""));
  } catch {
    return [];
  }

  return Promise.all(
    names.map(async (hand) => ({ hand, version: (await readManifest(hand))?.version ?? null })),
  );
}

function sendJson(res: ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  res.end(JSON.stringify(body));
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const path = url.pathname;

  if (path === "/health") return sendJson(res, 200, { ok: true, dev: isDev(config) });

  // bundle 是 secret-free 但**不等于可公开**(含 skill/prompt/profile 全文 = 思维资产本身),
  // 故必须上应用层准入 —— 这条是线 B 简报 §5 的硬约束。
  if (!(await verify(tokenFrom(req.headers), config))) {
    return sendJson(res, 401, { error: "unauthorized", detail: "缺少或无效的准入 token" });
  }

  if (req.method !== "GET") {
    return sendJson(res, 405, { error: "method_not_allowed", detail: "本服务只分发,不接受写入" });
  }

  await fetchBundles();

  if (path === "/bundles") return sendJson(res, 200, { hands: await listHands() });

  const m = /^\/bundles\/([^/]+?)(\.tar\.gz|\/manifest)$/.exec(path);
  if (!m) return sendJson(res, 404, { error: "not_found" });

  const [, hand, kind] = m;
  if (!HAND.test(hand)) return sendJson(res, 400, { error: "bad_hand", detail: "手名不合法" });

  const manifest = await readManifest(hand);
  if (!manifest) return sendJson(res, 404, { error: "no_bundle", detail: `bus 上没有 ${hand} 的 bundle` });

  if (kind === "/manifest") return sendJson(res, 200, manifest);

  // ADR-0066 ⑥:`manifest.version` 是内容哈希,也是公网侧的**缓存失效键**。
  // 不用字节/mtime/etag —— 实测同一内容两次构建 tar.gz 字节不同,按字节判会每轮白传。
  const etag = manifest.version ? `"${manifest.version}"` : undefined;
  if (etag && req.headers["if-none-match"] === etag) {
    res.writeHead(304, { etag });
    res.end();
    return;
  }

  const body = await gitBinary(["show", `origin/${BRANCH}:bundles/${hand}.tar.gz`]);
  res.writeHead(200, {
    "content-type": "application/gzip",
    "content-length": String(body.length),
    "x-content-type-options": "nosniff",
    ...(etag ? { etag, "cache-control": "private, max-age=0, must-revalidate" } : { "cache-control": "no-store" }),
  });
  res.end(body);
}

const server = createServer((req, res) => {
  handle(req, res).catch((e) => {
    sendJson(res, 500, { error: "internal", detail: e instanceof Error ? e.message : String(e) });
  });
});

server.listen(config.port, () => {
  console.log(
    `oc team-service :${config.port} · bus=${config.busDir}${isDev(config) ? " · 开发模式(未设准入)" : ""}`,
  );
});

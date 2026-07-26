import { writeFile, mkdir } from "node:fs/promises";
import { execFile } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { promisify } from "node:util";
import { config } from "./config.js";
import type { BrainSnapshot } from "../../contract/snapshot.js";
import type { Intent } from "../../contract/intent.js";

const run = promisify(execFile);

/**
 * bus 读写 —— 公网侧的**唯一**对外通道(ADR 0062/0063)。
 *
 * 铁律逐条落地:
 * · 公网只**读** `brain` 分支(私域推上来的状态流),只**写** `cockpit` 分支(意图流)。
 * · 公网不连私域、不持私域凭据;bus 用 repo 级 deploy key(PLAN §7.5)。
 * · 历史恒有界:每方向一分支、覆盖式单提交(`commit --amend` + `push --force-with-lease`),
 *   仓库 O(1)。意图不靠历史留存,靠 `pending.json` **全量携带** + `applied_intents` ack。
 */

function busPath(...parts: string[]): string {
  return resolve(join(config.busDir, ...parts));
}

async function git(args: string[]): Promise<string> {
  // `-c core.autocrlf=false`:bus 上的文件必须**字节稳定**——覆盖式推送 + force-with-lease
  // 的前提是同样内容产生同样字节。行尾转换由宿主 git 配置决定,会让服务的行为随机器漂移。
  const { stdout } = await run("git", ["-c", "core.autocrlf=false", ...args], {
    cwd: resolve(config.busDir),
    maxBuffer: 8 << 20,
  });
  return stdout;
}

/**
 * 拉最新状态流。**只 fetch、不 checkout** —— 读一律走 `git show <ref>:<path>`。
 *
 * 这不是洁癖:两条流在**同一个 checkout** 里走两个分支,若读依赖工作树当前在哪个分支,
 * 写意图(要 checkout cockpit)就会把读快照搞坏 —— 实测过:提完意图后 pending 读成空,
 * 面板上的意图两态跟着错。让读与工作树状态无关,这类耦合就结构性地没了。
 */
export async function pullBrain(): Promise<void> {
  await git(["fetch", "origin", "brain"]);
}

export async function readSnapshot(): Promise<BrainSnapshot> {
  const raw = await git(["show", `origin/brain:${config.snapshotPath}`]);
  return JSON.parse(raw) as BrainSnapshot;
}

export interface PendingQueue {
  schema_version: number;
  scope: string[];
  pending: Intent[];
}

const EMPTY_QUEUE: PendingQueue = { schema_version: 1, scope: ["team", "memory"], pending: [] };

export async function readPending(): Promise<PendingQueue> {
  try {
    await git(["fetch", "origin", "cockpit"]);
    const raw = await git(["show", `origin/cockpit:${config.pendingPath}`]);
    return JSON.parse(raw) as PendingQueue;
  } catch {
    return { ...EMPTY_QUEUE };
  }
}

/**
 * 追加一条意图并覆盖式推 `cockpit` 分支。
 *
 * `pending` **始终是全量未确认项**——覆盖推送因此不丢意图:私域应用后回写 `applied_intents`,
 * 公网下次写时才把已确认项剔除(PLAN §4.2)。
 */
export async function submitIntent(intent: Intent): Promise<void> {
  await git(["fetch", "origin", "cockpit"]);
  // `-f`:本服务在生产上**独占自己那份 clone**(公网机与私域机是两台机器,各自 clone),
  // 故丢弃本地残留是自愈而非破坏。不加 -f 的话,任何一次残留的脏文件都会让写意图永久失败
  // —— 实测踩过:另一条流刚写完文件,checkout 直接 "would be overwritten by checkout" 报死。
  await git(["checkout", "-f", "cockpit"]);
  await git(["reset", "--hard", "origin/cockpit"]);

  // 私域已 ack 的从队列里剔除,其余全量保留
  let applied = new Set<string>();
  try {
    await git(["fetch", "origin", "brain"]);
    const raw = await git(["show", `origin/brain:${config.snapshotPath}`]);
    applied = new Set((JSON.parse(raw) as BrainSnapshot).applied_intents ?? []);
  } catch {
    // 读不到状态流就不剔除 —— 宁可多留一条待确认,也不冒丢意图的险
  }

  const queue = await readPending();
  const next: PendingQueue = {
    ...EMPTY_QUEUE,
    pending: [...queue.pending.filter((p) => !applied.has(p.id)), intent],
  };

  const file = busPath(config.pendingPath);
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, `${JSON.stringify(next, null, 2)}\n`, "utf8");

  await git(["add", config.pendingPath]);
  // 覆盖式单提交:amend + force-with-lease,历史恒为 1 commit(ADR 0063)
  await git(["commit", "--amend", "-m", `cockpit intents @ ${new Date().toISOString()}`]);
  await git(["push", "--force-with-lease", "origin", "cockpit"]);
}

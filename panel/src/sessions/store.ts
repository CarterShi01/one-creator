import { randomUUID } from "node:crypto";
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type {
  SessionAnchor,
  SessionDetail,
  SessionGroup,
  SessionRef,
  SessionTurn,
} from "../../../contract/session.js";

/**
 * L2 会话索引 —— **只存索引,不存对话正文**(action-plane §5.4)。
 *
 * ## 这层为什么存在
 *
 * panel 本身是无状态 relay,`BotRunStore` 是纯内存 + TTL(终态 24h)。会话要活得比 run 久,
 * 所以需要一份能跨重启的索引。它存的是:
 *   · `SessionRef`(id / anchor / preview / 时间戳 / 跑过哪些行动)
 *   · 每一轮的**问题原文 + run 指针**
 *
 * **不存答案正文。** 答案在 `BotRunStore` 里,过期就没了 —— 那时列表仍能显示"我当时问了什么",
 * 但答案标成已过期,**不从别处伪造一份**。cockpit 不持对话真相,这条铁律不因为要做历史而破。
 *
 * ## 隔离
 *
 * 每条会话记 `owner`,列表按 owner 过滤 —— partner 之间不共池、不可见对方列表(§7.3②)。
 *
 * ## 落盘
 *
 * 单文件 JSON + 原子替换(写临时文件再 rename)。不引数据库:索引量级是几百条,
 * 引一个 DB 等于给公网面多一个要维护、要备份、要打补丁的东西。
 */

const MAX_SESSIONS_PER_OWNER = 200;
const MAX_TURNS_PER_SESSION = 100;
const PREVIEW_CHARS = 60;

interface StoredSession extends SessionDetail {
  owner: string;
}

interface Persisted {
  schema_version: 1;
  sessions: StoredSession[];
}

function nowIso(): string {
  return new Date().toISOString();
}

function preview(question: string): string {
  const line = question.replace(/\s+/g, " ").trim();
  return line.length > PREVIEW_CHARS ? `${line.slice(0, PREVIEW_CHARS)}…` : line;
}

export class SessionStore {
  private readonly path: string;
  private sessions: StoredSession[] = [];

  constructor(path: string) {
    this.path = path;
    this.load();
  }

  private load(): void {
    try {
      const raw = readFileSync(this.path, "utf8");
      const parsed = JSON.parse(raw) as Partial<Persisted>;
      this.sessions = Array.isArray(parsed?.sessions) ? parsed.sessions : [];
    } catch {
      // 首次启动 / 文件损坏 —— 从空开始。会话索引是便利,不该阻断面板启动。
      this.sessions = [];
    }
  }

  private flush(): void {
    const payload: Persisted = { schema_version: 1, sessions: this.sessions };
    try {
      mkdirSync(dirname(this.path), { recursive: true });
      // 原子替换:半截文件比没有文件更坏(下次启动会静默丢掉全部历史)。
      const tmp = `${this.path}.tmp`;
      writeFileSync(tmp, JSON.stringify(payload), "utf8");
      renameSync(tmp, this.path);
    } catch {
      // 落盘失败不回滚内存 —— 这一次会话仍然可用,只是重启后丢。响亮报错会打断正在进行的对话。
    }
  }

  private ownedBy(owner: string): StoredSession[] {
    return this.sessions.filter((session) => session.owner === owner);
  }

  create(owner: string, runtime: SessionRef["runtime"], anchor?: SessionAnchor): SessionDetail {
    const at = nowIso();
    const session: StoredSession = {
      schema_version: 1,
      id: `sess-${randomUUID()}`,
      hermes_session_id: null,
      runtime,
      ...(anchor ? { anchor } : {}),
      preview: "",
      created_at: at,
      updated_at: at,
      flow_ids: [],
      turns: [],
      owner,
    };
    this.sessions.unshift(session);
    // 按 owner 收上限:公网面不做无界仓库(§7.3①)。淘汰最旧的,不淘汰别人的。
    const mine = this.ownedBy(owner);
    if (mine.length > MAX_SESSIONS_PER_OWNER) {
      const doomed = new Set(mine.slice(MAX_SESSIONS_PER_OWNER).map((item) => item.id));
      this.sessions = this.sessions.filter((item) => !doomed.has(item.id));
    }
    this.flush();
    return strip(session);
  }

  list(owner: string): SessionRef[] {
    return this.ownedBy(owner)
      .slice()
      .sort((left, right) => right.updated_at.localeCompare(left.updated_at))
      .map((session) => {
        const { turns: _turns, owner: _owner, ...ref } = session;
        return ref;
      });
  }

  /** 按 anchor 聚合;未挂靠的落进 `anchor: null` 那一组,**排在最后**(它是兜底不是主视图)。 */
  grouped(owner: string): SessionGroup[] {
    const buckets = new Map<string, { anchor: SessionAnchor | null; sessions: SessionRef[] }>();
    for (const ref of this.list(owner)) {
      const key = ref.anchor ? `${ref.anchor.kind}:${ref.anchor.slug}` : "";
      const bucket = buckets.get(key);
      if (bucket) bucket.sessions.push(ref);
      else buckets.set(key, { anchor: ref.anchor ?? null, sessions: [ref] });
    }
    const groups = [...buckets.values()];
    return [
      ...groups.filter((group) => group.anchor !== null),
      ...groups.filter((group) => group.anchor === null),
    ];
  }

  get(owner: string, id: string): SessionDetail | null {
    const session = this.sessions.find((item) => item.id === id && item.owner === owner);
    return session ? strip(session) : null;
  }

  appendTurn(owner: string, id: string, turn: Omit<SessionTurn, "at">): SessionDetail | null {
    const session = this.sessions.find((item) => item.id === id && item.owner === owner);
    if (!session) return null;
    const entry: SessionTurn = { ...turn, at: nowIso() };
    session.turns = [...session.turns, entry].slice(-MAX_TURNS_PER_SESSION);
    session.updated_at = entry.at;
    // preview 取**首轮**而不是最后一轮:列表要回答"这是关于什么的对话",
    // 而那由它怎么开始决定;取最后一轮会让同一条会话在列表里不断变名字,找不回来。
    if (!session.preview) session.preview = preview(turn.question);
    if (turn.flow_id && !session.flow_ids.includes(turn.flow_id)) {
      session.flow_ids = [...session.flow_ids, turn.flow_id];
    }
    this.flush();
    return strip(session);
  }

  remove(owner: string, id: string): boolean {
    const before = this.sessions.length;
    this.sessions = this.sessions.filter((item) => !(item.id === id && item.owner === owner));
    if (this.sessions.length === before) return false;
    this.flush();
    return true;
  }
}

function strip(session: StoredSession): SessionDetail {
  const { owner: _owner, ...rest } = session;
  return rest;
}

export function defaultSessionStorePath(): string {
  return process.env.OC_SESSION_STORE ?? join(process.cwd(), ".state", "sessions.json");
}

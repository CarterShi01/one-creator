#!/usr/bin/env python3
"""rsshub/poller —— 入站感知的【连接器②:RSS 轮询器】(ADR 0042)。

订阅入站感知前门:把订阅的 RSSHub feed 里的【新 item】映射成 inbox JSON,落进共享 inbox
(= LangBot 用的同一份,经 env OC_LARK_INBOX,默认 /one-creator-inbox)。下游消费者
oc_inbox_consume.py / pull MCP inbox_reader.py 不区分来源、零改照单处理。

与 LangBot 插件的关系(连接器①②互补,见 README):
  ① LangBot = IM 入站转发(人 @OrgBot push,飞书长连接) —— 临时素材。
  ② 本 poller = 订阅源拉取(定时 poll RSSHub feed) —— 长期跟的号/话题。
  两者写同一份 inbox 契约,下游不变。

设计纪律(同 LangBot 哑管):
  - 纯 stdlib + feedparser,零 LLM token,不撞 ADR 0018 的 6-15 计量线。
  - 只感知 + 写 inbox 文件;真正分析由现有 oc-revolution 手做。
  - 原子写(tmp→os.replace):watcher 的 inotify 等 MOVED_TO,绝不读到半截。
  - seen-guid 持久化去重:item 被消费者移走后,下一轮轮询不会把同一条重写回 inbox。

inbox JSON 契约(连接器写,见 ../inbound/ / ../langbot/):
  {"msg_id","text","sender","chat_id","is_group","links":[...],"ts": <epoch int>}

用法:
  poller.py --once [--feeds feeds.yaml] [--inbox DIR]    ← 扫一遍即退(手动/排障)
  poller.py [--interval 1800] [--feeds feeds.yaml]       ← 常驻循环轮询(生产用这个,默认 1800s)
  生产部署 = compose 服务 rsshub-poller(轻量 python + feedparser);见 docker-compose.rsshub.yml。

RSS 本质是 poll(无 push 回调),故消费侧 LangBot 走 inotify-watch,本连接器走定时轮询 —— 各按源的脾性。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# 与 inbox_reader 一致的 URL 抽取(本连接器自带一份,避免依赖脑侧模块,保持纯哑管)。
URL_RE = re.compile(r"https?://[^\s<>\"'，。、]+")

# seen-guid 状态:记下已写过 inbox 的 item guid,防 item 被消费移走后重复写回。
STATE_DIR = os.path.join(HERE, ".state")
SEEN_PATH = os.path.join(STATE_DIR, "seen.json")


def inbox_dir():
    """共享 inbox 路径(= LangBot 同一份)。env OC_LARK_INBOX 优先,容器里默认 /one-creator-inbox。"""
    base = os.environ.get("OC_LARK_INBOX")
    if not base:
        base = ("/one-creator-inbox" if os.path.isdir("/one-creator-inbox")
                else os.path.join(HERE, "..", "langbot", "inbox"))
    return os.path.abspath(os.path.expanduser(base))


# --- 纯映射逻辑(无 I/O、无 feedparser,可单测) ----------------------------

def _strip_html(s):
    """粗暴去标签 + 压空白(摘要常含 HTML);零依赖,只为喂分析够用,不求完美。"""
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


def item_guid(entry):
    """item 的稳定唯一标识:优先 feed 给的 id/guid,回退 link,再回退 title 哈希。
    entry 是 dict-like(feedparser entry 或测试喂的 dict 均可)。"""
    for k in ("id", "guid"):
        v = entry.get(k)
        if v:
            return str(v)
    link = entry.get("link")
    if link:
        return str(link)
    title = entry.get("title") or ""
    return "h" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:16]


def _entry_links(entry):
    """item 链接:优先 entry.link,再从正文/摘要抽,去重保序。"""
    out = []
    link = entry.get("link")
    if link:
        out.append(str(link))
    blob = (entry.get("summary") or "") + " " + (entry.get("description") or "")
    for u in URL_RE.findall(blob):
        if u not in out:
            out.append(u)
    return out


def _entry_ts(entry):
    """item 时间 → epoch int。feedparser 给 published_parsed(time.struct_time);没有则用当前时间。"""
    for k in ("published_parsed", "updated_parsed"):
        tt = entry.get(k)
        if tt:
            try:
                return int(time.mktime(tt))
            except (TypeError, ValueError, OverflowError):
                pass
    return int(time.time())


def map_entry(entry, feed_name):
    """把一条 feed item 映射成 inbox JSON dict。纯函数,selftest 直接喂 dict 验。

    text = 标题 + 摘要(满足消费者 _is_processable:有链接 或 text≥8 字)。
    msg_id = guid 派生(去重 + 消费者 --run-id 幂等)。
    chat_id = feed 名(pull 面 recall_inbound 可按来源分组,同 LangBot 用群 id)。
    """
    guid = item_guid(entry)
    title = _strip_html(entry.get("title") or "")
    summary = _strip_html(entry.get("summary") or entry.get("description") or "")
    # 标题 + 摘要拼成 text;摘要截断防超长(分析只需要够判断的料)。
    text = title
    if summary and summary != title:
        text = (title + " — " + summary) if title else summary
    text = text[:2000].strip()
    # msg_id 用 guid 的安全哈希前缀(guid 可能含 url 特殊字符,做文件名不安全)。
    msg_id = "rss-" + hashlib.sha1(guid.encode("utf-8")).hexdigest()[:20]
    return guid, {
        "msg_id": msg_id,
        "text": text,
        "sender": feed_name,
        "chat_id": feed_name,
        "is_group": False,
        "links": _entry_links(entry),
        "ts": _entry_ts(entry),
    }


# --- 状态持久化(seen 去重) ----------------------------------------------

def load_seen():
    try:
        with open(SEEN_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except (OSError, ValueError):
        return set()


def save_seen(seen):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = SEEN_PATH + ".tmp"
    # 有上限地保存(防无限膨胀);保留最近的若干 guid 足够覆盖一个 feed 的窗口。
    arr = list(seen)[-5000:]
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False)
    os.replace(tmp, SEEN_PATH)


# 已 seed 的 feed 名(防回灌):首次遇到某源 → 把它当前全部条目标记已读、不落卡,
# 只接订阅【之后】发布的新内容(标准 RSS 阅读器行为)。否则首轮订阅会一次性灌 20-50 条 → 刷屏+烧 token。
SEEDED_PATH = os.path.join(STATE_DIR, "seeded.json")


def load_seeded():
    try:
        with open(SEEDED_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except (OSError, ValueError):
        return set()


def save_seeded(seeded):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = SEEDED_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(seeded), f, ensure_ascii=False)
    os.replace(tmp, SEEDED_PATH)


# --- 写 inbox(原子) ------------------------------------------------------

def write_item(inbox, item):
    """原子写 <msg_id>.json 到 inbox。返回是否真写(已存在=False)。"""
    os.makedirs(inbox, exist_ok=True)
    path = os.path.join(inbox, item["msg_id"] + ".json")
    if os.path.exists(path):
        return False
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False)
    os.replace(tmp, path)  # 原子写(tmp→rename):watcher inotify 等 MOVED_TO,不读半截
    return True


def is_processable(item):
    """与消费者 _is_processable 同口径:有链接 或 text≥8 字。空 item 不写,免占 inbox。"""
    return bool(item.get("links")) or len((item.get("text") or "").strip()) >= 8


# --- 轮询主体 -------------------------------------------------------------

def load_feeds(path):
    """读 feeds 配置:返回 [(name, url), ...]。优先 yaml(若装了 PyYAML),回退极简手解析。
    格式见 feeds.example.yaml:feeds: 列表,每项 {name, url}。"""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        import yaml  # PyYAML 若在则用它(更健壮)
        data = yaml.safe_load(raw) or {}
        feeds = data.get("feeds") or []
        return [(str(it.get("name") or it.get("url")), str(it["url"]))
                for it in feeds if it.get("url")]
    except ImportError:
        return _parse_feeds_minimal(raw)


def _parse_feeds_minimal(raw):
    """无 PyYAML 时的极简解析:只认 `- name: x` / `url: y` 两键的列表(够覆盖 example 格式)。"""
    out = []
    name = url = None
    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("#") or not s:
            continue
        if s.startswith("- "):
            if url:
                out.append((name or url, url))
            name = url = None
            s = s[2:].strip()
        m = re.match(r"(name|url)\s*:\s*(.+)", s)
        if m:
            key, val = m.group(1), m.group(2).strip().strip("'\"")
            if key == "name":
                name = val
            else:
                url = val
    if url:
        out.append((name or url, url))
    return out


def poll_once(feeds, inbox, seen, seeded=None, *, dry=False):
    """扫一遍所有 feed:新 item → 写 inbox。更新 seen/seeded。返回 (写入数, 跳过数, 失败 feed 数)。

    ★防回灌:首次遇到某 feed(名不在 seeded)→ 把它当前全部条目标记已读、**不落卡**,只接订阅
    之后发布的新内容。否则首轮订阅会一次性把 20-50 条历史灌进 inbox → watcher 逐条落卡烧 token。
    """
    import feedparser  # 仅此处需要;映射/去重逻辑不依赖它(故 selftest 可不装它)
    if seeded is None:
        seeded = set()
    n_write = n_skip = n_failfeed = 0
    for name, url in feeds:
        try:
            parsed = feedparser.parse(url)
        except Exception as e:
            print(f"✗ feed {name}: 解析失败 {e}")
            n_failfeed += 1
            continue
        entries = getattr(parsed, "entries", []) or []
        first_time = name not in seeded
        if first_time:
            # 首次订阅:当前条目全部当"已读历史",只标记不落卡。
            for entry in entries:
                guid, _ = map_entry(entry, name)
                seen.add(guid)
            seeded.add(name)
            print(f"⦿ {name}: 首次订阅,seed {len(entries)} 条历史为已读(不落卡),只接之后的新内容")
            continue
        for entry in entries:
            # feedparser entry 支持 .get();统一当 dict 用
            guid, item = map_entry(entry, name)
            if guid in seen:
                n_skip += 1
                continue
            if not is_processable(item):
                seen.add(guid)  # 空 item 也标记已见,免每轮重判
                n_skip += 1
                continue
            if dry:
                print(f"  (dry) {name}: would write {item['msg_id']}  {item['text'][:50]!r}")
                n_write += 1
                continue
            if write_item(inbox, item):
                print(f"✓ {name}: inbox <- {item['msg_id']} ({len(item['links'])} links)")
                n_write += 1
            else:
                n_skip += 1
            seen.add(guid)
    if not dry:
        save_seen(seen)
        save_seeded(seeded)
    print(f"poll 完:{n_write} 写入 / {n_skip} 跳过 / {n_failfeed} feed 失败")
    return n_write, n_skip, n_failfeed


def main(argv=None):
    ap = argparse.ArgumentParser(description="RSSHub feed → inbox 轮询连接器(ADR 0042 连接器②)")
    ap.add_argument("--feeds", default=os.path.join(HERE, "feeds.yaml"),
                    help="订阅源配置(默认 ./feeds.yaml;格式见 feeds.example.yaml)")
    ap.add_argument("--inbox", default=None, help="共享 inbox 目录(默认 env OC_LARK_INBOX)")
    ap.add_argument("--interval", type=int, default=1800,
                    help="常驻轮询间隔秒(默认 1800);加 --once 则忽略")
    ap.add_argument("--once", action="store_true", help="扫一遍即退(手动/排障);不加=常驻循环")
    ap.add_argument("--dry", action="store_true", help="只打印将写什么,不写 inbox 不存 seen")
    a = ap.parse_args(argv)

    inbox = os.path.abspath(os.path.expanduser(a.inbox)) if a.inbox else inbox_dir()
    if not os.path.isfile(a.feeds):
        print(f"feeds 配置不存在:{a.feeds}(cp feeds.example.yaml feeds.yaml 填真实 route)")
        return 0
    feeds = load_feeds(a.feeds)
    if not feeds:
        print(f"feeds 配置为空:{a.feeds} — 无事可做")
        return 0
    seen = load_seen()
    print(f"rsshub-poller: {len(feeds)} feed(s) → inbox {inbox}"
          + ("(once)" if a.once else f"(每 {a.interval}s 轮询)"))

    if a.once:
        poll_once(feeds, inbox, seen, dry=a.dry)
        return 0
    while True:
        try:
            poll_once(feeds, inbox, seen, dry=a.dry)
        except Exception as e:
            print(f"poller: 本轮异常(继续):{e}")
        time.sleep(max(60, a.interval))


if __name__ == "__main__":
    sys.exit(main())

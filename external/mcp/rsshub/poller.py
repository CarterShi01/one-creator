#!/usr/bin/env python3
"""Inbound connector 2: RSS poller.

Maps new items from subscribed RSSHub feeds into inbox JSON and drops them into
the shared inbox (the same one LangBot writes, via env OC_LARK_INBOX, default
/one-creator-inbox). Downstream consumers do not distinguish the source.

This complements the LangBot plugin, which forwards IM messages pushed by a
person; this poller pulls subscription sources on a timer. RSS has no push
callback, so LangBot watches with inotify while this one polls — each follows
its source's nature. Both write the same inbox contract.

Design discipline, same as the LangBot dumb pipe:
  - stdlib + feedparser only, zero LLM tokens.
  - Sense and write inbox files; real analysis happens in a hand.
  - Atomic writes (tmp then os.replace) so the watcher's inotify waits for
    MOVED_TO and can never read a half-written file.
  - Persistent seen-guid dedupe, so an item a consumer already moved away is
    never rewritten into the inbox on the next poll.

inbox JSON contract:
  {"msg_id","text","sender","chat_id","is_group","links":[...],"ts": <epoch int>}

Usage:
  poller.py --once [--feeds feeds.yaml] [--inbox DIR]   one sweep, then exit
  poller.py [--interval 1800] [--feeds feeds.yaml]      resident loop (production)

Production deploys as the rsshub-poller compose service; see
docker-compose.rsshub.yml.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# Same URL extraction as inbox_reader, kept local so this stays a dumb pipe with
# no dependency on brain-side modules.
URL_RE = re.compile(r"https?://[^\s<>\"'，。、]+")

# Guids already written to the inbox, so an item a consumer moved away is not
# written back on the next poll.
STATE_DIR = os.path.join(HERE, ".state")
SEEN_PATH = os.path.join(STATE_DIR, "seen.json")


def inbox_dir():
    """Shared inbox path, the same one LangBot uses. OC_LARK_INBOX wins;
    containers default to /one-creator-inbox."""
    base = os.environ.get("OC_LARK_INBOX")
    if not base:
        base = ("/one-creator-inbox" if os.path.isdir("/one-creator-inbox")
                else os.path.join(HERE, "..", "langbot", "inbox"))
    return os.path.abspath(os.path.expanduser(base))


# --- Pure mapping: no I/O, no feedparser, unit-testable ---------------------

def _strip_html(s):
    """Strip tags and collapse whitespace. Good enough to feed analysis, not a
    correct HTML parser."""
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


def item_guid(entry):
    """Stable item identity: the feed's id/guid, else link, else a title hash.

    `entry` is dict-like — a feedparser entry or a plain test dict."""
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
    """Item links: entry.link first, then any found in body or summary,
    deduped in order."""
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
    """Item time as an epoch int, from feedparser's published_parsed, else now."""
    for k in ("published_parsed", "updated_parsed"):
        tt = entry.get(k)
        if tt:
            try:
                return int(time.mktime(tt))
            except (TypeError, ValueError, OverflowError):
                pass
    return int(time.time())


def map_entry(entry, feed_name):
    """Map one feed item into an inbox JSON dict. Pure, so selftests feed dicts.

    text    = title plus summary, enough to satisfy the consumer's threshold.
    msg_id  = derived from the guid, giving dedupe and consumer idempotency.
    chat_id = the feed name, so the pull surface can group by source.
    """
    guid = item_guid(entry)
    title = _strip_html(entry.get("title") or "")
    summary = _strip_html(entry.get("summary") or entry.get("description") or "")
    # Title plus summary, truncated — analysis only needs enough to judge.
    text = title
    if summary and summary != title:
        text = (title + " — " + summary) if title else summary
    text = text[:2000].strip()
    # Hash the guid: it can contain URL characters that are unsafe in a filename.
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


# --- Persisted state (seen dedupe) ------------------------------------------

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
    # Bounded, so the file cannot grow forever; the most recent guids cover a
    # feed's window.
    arr = list(seen)[-5000:]
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False)
    os.replace(tmp, SEEN_PATH)


# Feeds already seeded. On first sight of a source every current entry is marked
# read without creating cards, so only items published after subscribing arrive
# — standard reader behaviour. Without it the first poll floods 20-50 items.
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


# --- Atomic inbox writes ----------------------------------------------------

def write_item(inbox, item):
    """Atomically write <msg_id>.json. Returns False if it already existed."""
    os.makedirs(inbox, exist_ok=True)
    path = os.path.join(inbox, item["msg_id"] + ".json")
    if os.path.exists(path):
        return False
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False)
    os.replace(tmp, path)  # the watcher waits for MOVED_TO, so it never reads a partial file
    return True


def is_processable(item):
    """Same threshold as the consumer: has links, or text of 8+ characters.
    Empty items are not written, so they never take up inbox space."""
    return bool(item.get("links")) or len((item.get("text") or "").strip()) >= 8


# --- Polling ----------------------------------------------------------------

def load_feeds(path):
    """Read the feeds config into [(name, url), ...].

    Uses PyYAML when available and falls back to a minimal parser. Format is in
    feeds.example.yaml: a `feeds:` list of {name, url}."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        import yaml  # more robust when it is installed
        data = yaml.safe_load(raw) or {}
        feeds = data.get("feeds") or []
        return [(str(it.get("name") or it.get("url")), str(it["url"]))
                for it in feeds if it.get("url")]
    except ImportError:
        return _parse_feeds_minimal(raw)


def _parse_feeds_minimal(raw):
    """Fallback parser: a list of `- name: x` / `url: y` pairs, which covers the
    example format."""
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
    """Sweep every feed, writing new items to the inbox and updating seen/seeded.

    Returns (written, skipped, failed feeds). A feed not yet in `seeded` has all
    its current entries marked read without creating cards, so subscribing never
    floods the inbox with history.
    """
    import feedparser  # only needed here, so selftests can run without it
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
            # First subscription: mark current entries read, create nothing.
            for entry in entries:
                guid, _ = map_entry(entry, name)
                seen.add(guid)
            seeded.add(name)
            print(f"⦿ {name}: 首次订阅,seed {len(entries)} 条历史为已读(不落卡),只接之后的新内容")
            continue
        for entry in entries:
            # feedparser entries support .get(), so treat them as dicts
            guid, item = map_entry(entry, name)
            if guid in seen:
                n_skip += 1
                continue
            if not is_processable(item):
                seen.add(guid)  # mark empty items seen too, so each poll skips them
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

#!/usr/bin/env python3
"""Export shared Notion databases to plain markdown.

Talks to the Notion API directly, taking NOTION_TOKEN from the process
environment or else from the managed Hermes provider home's `.env`. Each
database row becomes markdown: frontmatter, converted body blocks, internal
links rewritten as [[wikilinks]], and downloaded images. Output lands in a
staging area, one folder per database plus an index.md and a top-level README.

Usage: python3 oc_app/modules/notebook/operations/notion-import.py [--dbs <substr,substr>] [--no-images]

Re-running overwrites files of the same name, so it works for incremental imports.
"""
import sys, os, json, re, time, urllib.request, urllib.error, urllib.parse, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TOKEN = os.environ.get("NOTION_TOKEN")
if not TOKEN:
    import storage
    storage.root(required=True)
    provider_env = storage.provider_home("hermes").path / ".env"
    for line in provider_env.read_text().splitlines():
        if line.startswith("NOTION_TOKEN="):
            TOKEN = line.split("=", 1)[1].strip().strip('"').strip("'")
if not TOKEN:
    sys.exit("NOTION_TOKEN 未在进程环境或受管 Hermes Provider Home .env 找到")

OUT = ROOT / "notebook/imported-notion"   # staging area under the notebook tree
ASSETS = OUT / "_assets"
NVER = "2022-06-28"
DB_FILTER = "OurCause"
DO_IMAGES = "--no-images" not in sys.argv
TODAY = "2026-06-08"

def api(path, method="GET", body=None, params=None):
    url = "https://api.notion.com/v1" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={"Authorization": f"Bearer {TOKEN}", "Notion-Version": NVER,
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                time.sleep(0.34)  # rate limit to about 3 req/s
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(2 * (attempt + 1)); continue
            return {"object": "error", "code": e.code, "message": e.read().decode()[:200]}
        except Exception as e:
            if attempt < 4:
                time.sleep(1.5); continue
            return {"object": "error", "code": "net", "message": str(e)}
    return {"object": "error", "code": "retry", "message": "exhausted"}

def paginate(path, method="GET", body=None, max_pages=50):
    out, cur, seen = [], None, set()
    for _ in range(max_pages):
        if method == "POST":
            b = dict(body or {}); b["page_size"] = 100
            if cur: b["start_cursor"] = cur
            d = api(path, method, body=b)
        else:
            p = {"page_size": 100}
            if cur: p["start_cursor"] = cur
            d = api(path, method, params=p)
        if d.get("object") == "error":
            print(f"   ⚠️ {path}: {d.get('code')} {d.get('message')}"); break
        out += d.get("results", [])
        if not d.get("has_more"): break
        nc = d.get("next_cursor")
        if not nc or nc in seen: break   # cursor stopped advancing: avoid a loop
        seen.add(nc); cur = nc
    return out

PAGE_FETCH_CAP = 80          # cap children fetches so a huge or deeply nested page cannot hang
STATE = {"fetches": 0, "trunc": False}
def fetch_children(block_id):
    if STATE["fetches"] >= PAGE_FETCH_CAP:
        STATE["trunc"] = True
        return []
    STATE["fetches"] += 1
    return paginate(f"/blocks/{block_id}/children")

def sanitize(name):
    name = re.sub(r'[/\\:*?"<>|#^\[\]]', "-", name).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    return (name or "untitled")[:80]

def page_title(p):
    for v in p.get("properties", {}).values():
        if v.get("type") == "title":
            t = "".join(x.get("plain_text", "") for x in v.get("title", []))
            if t: return t
    return "(无标题)"

ID2SLUG = {}  # notion id without dashes -> wikilink name

def norm(i): return (i or "").replace("-", "")

def rt_to_md(rt):
    out = []
    for t in rt or []:
        txt = t.get("plain_text", "")
        if not txt and t.get("type") != "mention": continue
        # Internal link to wikilink
        href = t.get("href")
        mid = None
        if t.get("type") == "mention" and t["mention"].get("type") == "page":
            mid = t["mention"]["page"].get("id")
        if not mid and href:
            m = re.search(r"([0-9a-f]{32})", href.replace("-", ""))
            if m and norm(m.group(1)) in ID2SLUG: mid = m.group(1)
        if mid and norm(mid) in ID2SLUG:
            out.append(f"[[{ID2SLUG[norm(mid)]}]]"); continue
        a = t.get("annotations", {})
        if a.get("code"): txt = f"`{txt}`"
        if a.get("bold"): txt = f"**{txt}**"
        if a.get("italic"): txt = f"*{txt}*"
        if a.get("strikethrough"): txt = f"~~{txt}~~"
        if href and not mid: txt = f"[{txt}]({href})"
        out.append(txt)
    return "".join(out)

def dl_image(block, idx):
    if not DO_IMAGES: return None
    img = block.get("image", {})
    url = (img.get("file") or img.get("external") or {}).get("url")
    if not url: return None
    if img.get("type") == "external": return url  # keep external links as-is
    try:
        ASSETS.mkdir(parents=True, exist_ok=True)
        ext = re.search(r"\.(png|jpg|jpeg|gif|webp|svg)", url.split("?")[0], re.I)
        ext = ext.group(0) if ext else ".png"
        fn = f"{block['id'].replace('-','')[:12]}{ext}"
        dest = ASSETS / fn
        if not dest.exists():
            with urllib.request.urlopen(url, timeout=25) as resp, open(dest, "wb") as fo:
                fo.write(resp.read())
            time.sleep(0.2)
        return f"../_assets/{fn}"
    except Exception:
        return url  # on failure keep the original url

def blocks_md(blocks, depth=0):
    lines, pad = [], "  " * depth
    for b in blocks:
        t = b.get("type"); d = b.get(t, {})
        rt = d.get("rich_text", [])
        if t == "paragraph":
            lines.append(pad + rt_to_md(rt) if rt else "")
        elif t in ("heading_1", "heading_2", "heading_3"):
            lines.append(("#" * int(t[-1])) + " " + rt_to_md(rt))
        elif t == "bulleted_list_item":
            lines.append(pad + "- " + rt_to_md(rt))
        elif t == "numbered_list_item":
            lines.append(pad + "1. " + rt_to_md(rt))
        elif t == "to_do":
            lines.append(pad + f"- [{'x' if d.get('checked') else ' '}] " + rt_to_md(rt))
        elif t == "toggle":
            lines.append(pad + "- " + rt_to_md(rt))
        elif t == "quote":
            lines.append(pad + "> " + rt_to_md(rt))
        elif t == "callout":
            emoji = (d.get("icon") or {}).get("emoji", "💡")
            lines.append(pad + f"> {emoji} " + rt_to_md(rt))
        elif t == "code":
            lang = d.get("language", "")
            lines.append("```" + (lang if lang and lang != "plain text" else ""))
            lines.append("".join(x.get("plain_text", "") for x in rt))
            lines.append("```")
        elif t == "divider":
            lines.append("---")
        elif t == "image":
            p = dl_image(b, len(lines))
            cap = rt_to_md(d.get("caption", []))
            if p: lines.append(f"![{cap}]({p})")
        elif t in ("bookmark", "embed", "video", "file", "pdf"):
            u = (d.get("external") or d.get("file") or {}).get("url") or d.get("url", "")
            if u: lines.append(pad + f"[{t}]({u})")
        elif t == "equation":
            lines.append("$$" + d.get("expression", "") + "$$")
        elif t == "child_page":
            lines.append(pad + f"- 📄 子页:{d.get('title','')}（未展开)")
        elif t == "child_database":
            lines.append(pad + f"- 🗂 子库:{d.get('title','')}（未展开)")
        elif t in ("column_list", "column", "synced_block"):
            pass  # the children recursion below handles it
        elif t == "table":
            pass  # rendered by its table_row children
        elif t == "table_row":
            cells = d.get("cells", [])
            lines.append("| " + " | ".join(rt_to_md(c) for c in cells) + " |")
        else:
            if rt: lines.append(pad + rt_to_md(rt))
        # Recurse into child blocks: toggles, nested lists, columns, tables
        if b.get("has_children") and t not in ("child_page", "child_database"):
            kids = fetch_children(b['id'])
            ind = depth + 1 if t in ("bulleted_list_item", "numbered_list_item", "to_do", "toggle") else depth
            lines += blocks_md(kids, ind)
    return lines

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Find the target databases
    dbs = [r for r in paginate("/search", "POST", {"filter": {"property": "object", "value": "database"}})
           if DB_FILTER in "".join(x.get("plain_text", "") for x in r.get("title", []))]
    if not dbs:
        sys.exit(f"没找到标题含 '{DB_FILTER}' 的数据库")
    # Fetch every row first to build the id-to-slug map internal links need
    db_rows = {}
    for db in dbs:
        title = "".join(x.get("plain_text", "") for x in db.get("title", [])) or "untitled-db"
        rows = paginate(f"/databases/{db['id']}/query", "POST")
        db_rows[db["id"]] = (title, rows)
        ID2SLUG[norm(db["id"])] = sanitize(title)
        for r in rows:
            ID2SLUG[norm(r["id"])] = sanitize(page_title(r))
    # Export
    manifest = []
    for dbid, (title, rows) in db_rows.items():
        folder = OUT / sanitize(title)
        folder.mkdir(parents=True, exist_ok=True)
        idx = [f"# {title}", "", f"> 从 Notion 导入(staging)· {len(rows)} 篇 · {TODAY}", ""]
        for r in rows:
            t = page_title(r); slug = sanitize(t)
            if (folder / f"{slug}.md").exists():   # resume: skip what is already exported
                idx.append(f"- [[{slug}]] — {r.get('last_edited_time','')[:10]}")
                manifest.append((title, t, -1)); print(f"   ↩ 跳过(已存在) {title}/{slug}.md", flush=True); continue
            STATE["fetches"] = 0; STATE["trunc"] = False
            blocks = fetch_children(r['id'])
            body = "\n".join(blocks_md(blocks)).strip()
            if STATE["trunc"]:
                body += "\n\n> ⚠️ 页面过大,已按上限截断;完整内容见 source_url。"
            fm = ["---", f'title: "{t}"', f'notion_id: "{r["id"]}"',
                  f'source_url: "{r.get("url","")}"',
                  f'created: "{r.get("created_time","")[:10]}"',
                  f'last_edited: "{r.get("last_edited_time","")[:10]}"',
                  f'imported: "{TODAY}"',
                  f'tags: [imported-notion, "ourcause/{sanitize(title)}"]',
                  "status: material", "---", "", f"# {t}", ""]
            (folder / f"{slug}.md").write_text("\n".join(fm) + body + "\n", encoding="utf-8")
            idx.append(f"- [[{slug}]] — {r.get('last_edited_time','')[:10]}")
            manifest.append((title, t, len(body)))
            print(f"   ✓ {title}/{slug}.md  ({len(body)} 字符)")
        (folder / "index.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
        print(f"  📁 {title}: {len(rows)} 篇 → {folder}")
    # Top-level README
    rd = ["# imported-notion(暂存区)", "",
          f"> {TODAY} 从 Notion 导入 · 共 {len(manifest)} 篇 · status: staging。",
          "> 审过后再决定升进 notebook/knowledge 或留作 idea 库。原样可重跑覆盖。", "", "## 库", ""]
    for db in dbs:
        title = "".join(x.get("plain_text", "") for x in db.get("title", []))
        rd.append(f"- [[{sanitize(title)}/index|{title}]]")
    (OUT / "README.md").write_text("\n".join(rd) + "\n", encoding="utf-8")
    print(f"\n✅ 完成:{len(manifest)} 篇 → {OUT}")

if __name__ == "__main__":
    main()

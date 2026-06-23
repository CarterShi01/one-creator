#!/usr/bin/env python3
"""oc_inbox_consume —— 入站感知的【脑侧消费者 / push 面】(ADR 0042)。

入站子系统 `external/mcp/inbound/` 的 push 脸(pull 脸 = 同目录 server.py 的 MCP)。两脸共用一个
inbox 基底 + 同一个 `inbox_reader`(路径解析 + URL 抽取一处真相);连接器(LangBot 插件)只写 inbox,
保持纯哑管。本脚本跑在 **brain/agent 容器**(有 vendor hermes_cli + 活的 kanban.db),扫 inbox,
每条素材调 `workflow.py instantiate oc-content-intel.yaml --board oc-content --set ...` 落卡 → 触发分析 DAG,
然后把 JSON 归档。零 LLM、纯 stdlib + subprocess。

★事件驱动(`--watch`,推荐):inotify 阻塞等 inbox 出新文件,来一条立刻落卡 —— 零轮询、零 cron。
  IM 是 push 源(长连接 → 插件即时写文件),消费侧也该 push,不该拿 cron 去 poll。

为什么"inbox 文件 + watcher"而非连接器直连大脑:
  落卡的唯一路径是 workflow.py(进程内写 kanban.db,需 vendor hermes_cli),它住在脑容器。
  让连接器只丢文件 = 它保持纯哑管(零依赖、零网络、不撞 6-15);落卡留在脑里(正确归属)。
  文件 = 持久缓冲(长连接事件不可重放,trigger 偶尔挂掉文件还在);inotify = 即时触发。两者兼得。

inbox JSON 约定(连接器写,见 ../langbot/):
  {"msg_id": "...", "text": "...", "sender": "...", "chat_id": "...", "links": ["https://..."], "ts": 0}

用法:
  oc_inbox_consume.py --watch [--inbox DIR] [--board SLUG]      ← 常驻、事件驱动(生产用这个)
  oc_inbox_consume.py [--inbox DIR] [--board SLUG] [--dry]       ← 扫一遍即退(手动/排障)
  生产部署 = compose 服务 oc-inbox-watcher(脑镜像跑 --watch);见 docker-compose.inbound.yml。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inbox_reader as R  # 共享 inbox 路径解析 + URL 抽取(pull/push 同一处真相)
import extract            # 抽取分流(截图→VLM / 文章→正文 / 链接→转写),落卡前把素材统一成文本

DEFAULT_INBOX = R.inbox_dir()
DEFAULT_WORKFLOW = os.environ.get(
    "OC_CONTENT_WORKFLOW", "/one-creator/workflows/oc-content-intel.yaml")
DEFAULT_BOARD = os.environ.get("OC_CONTENT_BOARD", "oc-content")
WORKFLOW_PY = os.environ.get(
    "OC_WORKFLOW_PY", "/one-creator/workflows/scripts/workflow.py")


def _slug(msg_id, text):
    """报告文件名片段:优先 msg_id,回退 text 前缀;清成安全字符。"""
    base = (msg_id or (text or "item")[:24] or "item").strip()
    s = re.sub(r"[^0-9A-Za-z_-]+", "-", base).strip("-")
    return s[:48] or "item"


def _is_processable(item):
    """有链接、或有像样文本、或有截图 → 值得喂给分析(甄别价值交给 workflow 的 read 步,这里只挡空)。"""
    return (bool(R.first_url(item)) or len((item.get("text") or "").strip()) >= 8
            or bool(item.get("image_files")) or bool(item.get("image_ids")))


def instantiate(item, *, board, workflow, dry, source_text=None, source_kind="text"):
    url = R.first_url(item)
    text = (item.get("text") or "").strip()
    if source_text is None:
        source_text = text
    slug = _slug(item.get("msg_id"), text or source_text)
    cmd = [sys.executable, WORKFLOW_PY, "instantiate", workflow,
           "--board", board,
           "--run-id", slug,        # ★稳定 run-id(= msg 派生 slug)→ idempotency_key 固定 → 同一条消息重处理不重复落卡
           "--set", f"source_url={url}",
           "--set", f"source_text={source_text}",
           "--set", f"source_kind={source_kind}",
           "--set", f"slug={slug}"]
    # evolve 由 host claude -p worker 做 → 需 host 路径(覆盖 yaml 的容器路径默认)。经 watcher env 配。
    for key, env in (("notebook_dir", "OC_REPORT_NOTEBOOK_DIR"),
                     ("notebook_url", "OC_REPORT_NOTEBOOK_URL"),
                     ("feishu", "OC_REPORT_FEISHU")):
        v = os.environ.get(env)
        if v:
            cmd += ["--set", f"{key}={v}"]
    if dry:
        cmd.append("--dry")
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def consume(inbox, *, board, workflow, dry):
    pending_dir = inbox
    done_dir = os.path.join(inbox, "_processed")
    os.makedirs(done_dir, exist_ok=True)
    n_ok = n_skip = n_fail = 0
    for name in sorted(os.listdir(pending_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(pending_dir, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                item = json.load(f)
        except Exception as e:
            print(f"✗ {name}: 坏 JSON 跳过 ({e})")
            n_fail += 1
            continue
        if not _is_processable(item):
            print(f"· {name}: 空内容,跳过")
            os.replace(path, os.path.join(done_dir, name))
            n_skip += 1
            continue
        # 落卡前抽取分流:截图→VLM / 公众号→正文 / 链接→转写(Phase 2)/ 文字→原样
        try:
            enriched = extract.enrich(item, pending_dir)
        except Exception as e:
            print(f"  ! {name}: 抽取异常,退回原文 ({e})")
            enriched = {"source_text": (item.get("text") or "").strip(), "source_kind": "text"}
        ok, detail = instantiate(item, board=board, workflow=workflow, dry=dry,
                                 source_text=enriched.get("source_text"),
                                 source_kind=enriched.get("source_kind", "text"))
        if ok:
            print(f"✓ {name}: 已落卡 → {board}" + (" (dry)" if dry else ""))
            if not dry:
                os.replace(path, os.path.join(done_dir, name))
            n_ok += 1
        else:
            print(f"✗ {name}: instantiate 失败,留在 inbox 重试\n{detail[-400:]}")
            n_fail += 1
    print(f"inbox 消费完:{n_ok} 落卡 / {n_skip} 跳过 / {n_fail} 失败")
    return n_ok, n_skip, n_fail


def watch(inbox, *, board, workflow, dry):
    """事件驱动(非轮询):用 inotify 阻塞等 inbox 出新文件,来一个立刻 consume。零 cron、零 poll。

    依赖无关:直接经 libc inotify(Linux),不引第三方包。插件原子写 tmp→rename(.json),
    IN_MOVED_TO 捕获该 rename;IN_CREATE 兜底。任一事件 → drain 全部 .json(consume 幂等)。
    """
    import ctypes
    IN_CREATE, IN_MOVED_TO = 0x00000100, 0x00000080
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    os.makedirs(os.path.join(inbox, "_processed"), exist_ok=True)  # 先建,免得它的 CREATE 自触发
    fd = libc.inotify_init()
    if fd < 0:
        raise OSError(ctypes.get_errno(), "inotify_init 失败")
    if libc.inotify_add_watch(fd, inbox.encode(), IN_CREATE | IN_MOVED_TO) < 0:
        raise OSError(ctypes.get_errno(), f"inotify_add_watch 失败:{inbox}")
    print(f"oc-inbox-watcher: 事件驱动监听 {inbox}(inotify,无轮询)")
    consume(inbox, board=board, workflow=workflow, dry=dry)  # 先 drain 启动前积压
    while True:
        os.read(fd, 4096)  # 阻塞直到内核报文件事件(纯 push,不 poll)
        try:
            consume(inbox, board=board, workflow=workflow, dry=dry)
        except Exception as e:
            print(f"watcher: consume 异常(继续监听):{e}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="LangBot 入站 inbox → workflow 落卡消费者")
    ap.add_argument("--inbox", default=DEFAULT_INBOX)
    ap.add_argument("--board", default=DEFAULT_BOARD)
    ap.add_argument("--workflow", default=DEFAULT_WORKFLOW)
    ap.add_argument("--dry", action="store_true", help="只跑 instantiate --dry,不落卡不归档")
    ap.add_argument("--watch", action="store_true",
                    help="★事件驱动常驻(inotify,推荐):来一条立刻落卡,零轮询。不加=扫一遍即退")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.inbox):
        if a.watch:
            os.makedirs(a.inbox, exist_ok=True)  # 常驻模式:先建好再监听
        else:
            print(f"inbox 目录不存在:{a.inbox}(LangBot 未起或未挂卷)— 无事可做")
            return 0
    if a.watch:
        watch(a.inbox, board=a.board, workflow=a.workflow, dry=a.dry)
    else:
        consume(a.inbox, board=a.board, workflow=a.workflow, dry=a.dry)
    return 0


if __name__ == "__main__":
    sys.exit(main())

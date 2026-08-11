#!/usr/bin/env python3
"""notify_awaiting — 「有卡在等你」的**零 token** 推送(ADR 0018 的功能在新架构下的落点)。

## 它替代的是什么

bridge 时代这条通知挂在 **spawn 那一刻**:dispatcher 把卡派给外部手 → 起 `bridge.py`
代持 run → 顺手发一条飞书「🔔 有卡,去 CC @role 处理」。一卡一进程,**天然去重**。

ADR 0110/0111 之后 bridge 删除、外部手从**推**改成**拉**(`/work` 领租约)——
于是**没有"spawn"这个时刻了**,那条推送失去触发点。功能本身没有过时:
创始人不可能一直盯着座舱,「有活等你」仍然需要一条带外通道。

## 新架构下它该是什么形状

照抄旧触发点是不可能的(那个时刻不存在了)。按现有架构里同类件的形状重建:

  · **周期扫描 + 阈值才响** —— 与 `learning-heartbeat.sh` 同款(三个年龄检查,超限才推)
  · **零 LLM 零 token** —— native cron `--no_agent`,与 `housekeeping_tick` 同款;
    `capability-map.md` 把飞书通知列为「免费通道」,这条纪律不破
  · **exception-first** —— 没有等你的卡就**一个字都不发**(而不是每跳报一次平安)
  · **拉模型的语义**:推送只说"有新活",人再自己 `/work` 去拉。
    它**不派活、不改卡、不碰租约** —— 单写者(ADR 0009)不破。

## 三条判据(决定"什么才算在等你")

1. **候选来自 `awaiting_hand_multi`** —— 与 `/work` 取活面**同一个函数**。
   用同一个源才能保证"通知说有、点进去却没有"不会发生。
2. **已被领走的不算** —— 卡上有活租约 = 已经有手在做,再喊就是骚扰。
   判据是 `work_lease.held_map`,与座舱 lease 列同源。
3. **每张卡只喊一次** —— 靠 OUTBOX 的**幂等键**(`<card>:notify`)去重,
   不新建状态表。第二次扫到同一张卡时 `emit_event` 返回 `dedup=True`,直接跳过。
   > 刻意**不做**"解阻后重新喊":推送是"有新活"的信号,不是催办。
   > 催办是 `/next` 的活(它本来就按 exception-first 排注意力)。

Usage(Hermes no-agent cron,例:每 10 分钟):
    */10 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                  /one-creator/brain-mcp/offline/housekeeping/notify_awaiting.py [board]
"""
import os
import sys

# restructure: 上溯找 brain-mcp 根 + import _paths(同 housekeeping_tick)
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402
import kanban_tools as K  # noqa: E402
import work_lease as LEASE  # noqa: E402


def _live_boards():
    """该被扫的板 = **存在的板**(`known_boards()`)。

    2026-08-11(ADR 0112):`live_boards()` 那层补偿删了。它存在的全部理由是
    「Hermes 没有删板原语,`known_boards()` 随历史线性增长且永不回落」——
    而新落点下关单 = 整个 unit 目录 archive(`memory_space.archive_unit`,
    下划线开头 → `units()` 天然不列),**板会真的消失**。补偿的对象没有了,补偿也就该退。
    """
    return K.known_boards() or []


def collect(boards=None, emit=None, held_map=None):
    """扫出「没人在做、且还没喊过」的卡。返回 `[{board, id, title, assignee}]`。

    `emit` / `held_map` 可注入 → 离线选测不碰真 OUTBOX/租约。
    """
    emit = emit or K.emit_event
    held_of = held_map or LEASE.held_map
    targets = list(dict.fromkeys(boards or _live_boards() or []))
    if not targets:
        return []

    try:
        raw = K.awaiting_hand_multi(targets)
    except Exception as error:  # noqa: BLE001 — 扫不动就不发,别把 cron 弄崩
        print("notify_awaiting: awaiting_hand_multi 失败:%s" % error, file=sys.stderr)
        return []

    held_cache = {}
    fresh = []
    for card in (raw.get("awaiting") or []):
        board, cid = card.get("board"), card.get("id")
        if not board or not cid:
            continue
        if board not in held_cache:
            try:
                held_cache[board] = held_of(board) or {}
            except Exception:  # noqa: BLE001 — 租约读不到 → 保守跳过(宁可不喊,不错喊)
                held_cache[board] = None
        held = held_cache[board]
        if held is None or cid in held:
            continue                      # 已被领走(或判不了)→ 不喊
        # 幂等键去重:同一张卡第二次扫到时 emit 返回 dedup=True
        res = emit(cid, "status", payload={"notified": "awaiting-hand"},
                   idempotency_key="%s:notify" % cid, board=board) or {}
        if res.get("error") or res.get("dedup"):
            continue
        fresh.append({"board": board, "id": cid,
                      "title": card.get("title"), "assignee": card.get("assignee")})
    return fresh


def render(cards):
    """一条飞书消息。**只在有卡时被调用** —— 没有"今日无事"这种消息。"""
    lines = ["🔔 有 %d 张卡在等你(去 CC 里 `/work` 领)" % len(cards)]
    for c in cards[:10]:
        lines.append("  · [%s] %s — %s" % (c.get("assignee") or "-",
                                           c.get("title") or c["id"], c["board"]))
    if len(cards) > 10:
        lines.append("  …… 另有 %d 张" % (len(cards) - 10))
    return "\n".join(lines)


def main(argv):
    board = argv[0] if argv else None
    cards = collect([board] if board else None)
    if not cards:
        print("notify_awaiting: 没有在等的卡,不发(exception-first)")
        return 0
    text = render(cards)
    try:
        import lark_notify                                # noqa: PLC0415
        ok, detail = lark_notify.send_text(text)
        print("notify_awaiting: %d 张 → 飞书 %s(%s)"
              % (len(cards), "已发" if ok else "失败", detail))
    except Exception as error:  # noqa: BLE001 — 通知失败不该让 cron 变红
        print("notify_awaiting: 飞书发送异常(仅本地日志):%s" % error, file=sys.stderr)
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

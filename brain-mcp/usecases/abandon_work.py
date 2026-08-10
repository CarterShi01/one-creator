"""Use cases for abandoning or canceling WorkItems.

两个动作不是一回事,别合并:
  · `abandon_plan` —— 这件事**达成了**,剩下的卡不做了(WorkItem 仍 active)
  · `run_cancel`   —— 这件事**不做了**(WorkItem 迁到 canceled)
"""

import workitem_operations as OPS


def run_abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    """★ 仍走 `workitem_operations` —— 它**不写 WorkItem 的任何字段**
    (作废后代 Card、root 收敛成 done,WorkItem 自己仍 active),
    所以它不是任何一种写 kind,不在 G8 的搬迁范围里。
    """
    return OPS.abandon_plan(service, workitem_ref, reason, actor)


def run_cancel(workitem_ref, expected_revision):
    """★ 2026-08-10(ADR 0103 · G8):实现已搬进公民,这里是**纯委派**。

    `workitem_operations.cancel` / `workitem_service.cancel` 都已删,继任者
    `workitem.manager.workitem_cancel`(@transition;子图作废在状态迁移**之前**,
    归档失败就整件不迁,不留「WorkItem 已 canceled 但卡还在跑」的错配)。

    签名去掉 `service` / `actor`,理由同 `accept_work.run`:
      · `service` 是"用哪份 runtime",接线时决定,不是每次调用带的
      · `actor` 由公民钉成 `workitem-runtime` —— 归属不该由调用方说了算

    ⚠️ **不在这里接端口** —— 那是组装层(`app/wiring.py`)的活;
    用例不 import `app`(不变量 2c:写编排不碰组装层)。
    """
    import citizen_reflect as reflect
    from workitem.manager import WorkItemManager
    return reflect.call_write(WorkItemManager, "workitem_cancel", {
        "workitem_ref": workitem_ref,
        "expected_revision": expected_revision,
    })

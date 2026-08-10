"""Use case: accept a completed WorkItem.

★ 2026-08-10(ADR 0103 · G8):实现已搬进公民。`workitem_operations.accept` 与
`workitem_service.accept` 都删了,继任者是 `workitem.manager.workitem_accept`
(@transition,四道运行期前置全部经端口)。

本模块留着是因为它是用例层的一格(`selftest_architecture` 钉了用例模块闭集),
也是"盖章"这件事在 brain-mcp 侧的名字。它现在是**纯委派** ——
往里塞回任何一段逻辑就是第二份实现。
"""

import citizen_reflect as reflect
from workitem.manager import WorkItemManager


def run(workitem_ref, artifact_index_ref, expected_revision):
    """⚠️ **不在这里接端口。** 接线是组装层(`app/wiring.py`)的活,
    用例不 import `app`(不变量 2c:写编排不碰组装层)——
    调用方要么跑过 composition root,要么自己接(离线选测就是后者)。

    `service` / `actor` 两个参数一并去掉:
      · `service` 是"用哪份 runtime",那是接线时决定的,不是每次调用带的
      · `actor` 由公民钉成 `workitem-runtime` —— "谁盖的章"是归属,
        不该由调用方说了算(与 `created_by_ref` 同一条判据)
    """
    return reflect.call_write(WorkItemManager, "workitem_accept", {
        "workitem_ref": workitem_ref,
        "artifact_index_ref": artifact_index_ref,
        "expected_revision": expected_revision,
    })

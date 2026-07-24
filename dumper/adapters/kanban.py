"""dumper · adapters/kanban — 看板只读适配器(FIELD-MAP §1.3 / §1.2)。

真相源:kanban(`brain-mcp/native/kanban/kanban_tools.py`)。
读法:`board_digest()` 一个函数就给全 running / ready / blocked + 自游标以来的事件 + 新游标。

⚠ **persona 约束(FIELD-MAP §2.4)**:`recall_board` 的整板视图对"手"是 denied 的
(ADR 0011 失明,全板视野不给打工手)。本适配器绕开 MCP 意图层、**直调 native 层**
`kanban_tools`,因此不受 persona 门限制——但这也意味着**它必须只在私域脑宿主上跑**。

本模块【只读】,绝不写看板。写动作一律路由到座舱工具(`kanban_complete/block/claim`)。
"""
import _bootstrap


def _tools():
    _bootstrap.ensure_brain_mcp()
    # eager import hermes_native;裸 host 无 hermes 时抛 —— 由 probe 兜成 ok:false
    import kanban_tools as K
    return K


def digest(board=None, since_event_id=0, limit=20):
    """整板快照 + 事件。返回 `board_digest()` 原样,由 whitelist 负责裁剪。"""
    K = _tools()
    return K.board_digest(board=board, since_event_id=since_event_id, limit=limit)

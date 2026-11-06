# Notebook authority

当前 **local-implemented / production-blocked**：Markdown adapter 复用 [FileStore](../../../storage/files.py)，
保留 native Vault、mtime CAS、capture/trash 和 Git 使用。共享读只打开预置 lock；安装/import 须显式初始化，
不能由只读请求创建锁或在缺 mount 时造空库。native 编辑不服从协作锁，恢复/备份仍需人工窗口。
独立灾备见 [operations](operations/README.md)；全量测试和剩余生产门见
[最终状态](../../../docs/evidence/oc-owned-storage-final-status-2026-09-10.md)。不改变 SilverBullet/provider 内部。

The Notebook module owns notebook refs, query/capture/CRUD semantics, the
path-safe Markdown/Git adapter, and the Vault sync script. Content custody is
selected explicitly through `OC_NOTEBOOK_DIR`; this source tree is never a
fallback vault.

Any authorized external Agent may open the public `notebook` Contexture Role.
Its token carries a server-enforced selection ceiling, and every read/write goes
through OC MCP; Core does not mount an Agent Home or publish a provider-specific
Notebook Profile. Cockpit's peer “原文浏览” tab remains a read-only, on-demand view
of the same Authority.

The SilverBullet serving provider lives in `providers/silverbullet/`. Its index
is derived and may be rebuilt; notebook content remains in the configured
Markdown/Git vault. Synchronization/import operations live beside this module
under `operations/`. Operations only registers
`operations/notebook-backup.sh` on the OC host at a 15-minute interval; note
mutations never start Git synchronization inline.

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

The live Agent surface is a dedicated Notebook Hermes. It receives only the
Contexture selection `notebook,team/notebook-editor`, has no direct Vault mount,
and its Hand token carries the same server-enforced `contexture_select` ceiling.
It must perform all reads and writes through OC MCP. Cockpit's peer “原文浏览”
tab remains a read-only, on-demand view of the same Authority.

The SilverBullet serving provider lives in `providers/silverbullet/`. Its index
is derived and may be rebuilt; notebook content remains in the configured
Markdown/Git vault. Synchronization/import operations live beside this module
under `operations/`. Operations only registers
`operations/notebook-backup.sh` on the OC host at a 15-minute interval; note
mutations never start Git synchronization inline.

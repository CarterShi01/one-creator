# 存储收敛旧路径(已被 Storage Custody 取代)

> 状态: superseded · 2026-08-12

本文原计划以 Basic Memory 为中心、迁移旧 `~/.oc/work` 和 Hermes Home 内业务数据。随后的架构裁决已经变为:

- 顶层 `storage/` + 唯一 `$OC_STORAGE_ROOT`。
- Storage Catalog 统一物理寻址，业务语义仍归各一级公民。
- Work Context/Backlog 收敛到 `work.unit`，运行态收敛到 principal `oc.db`。
- Hermes Home 只作为受管 Provider Home，不是 OC Memory/Project/Work 根。
- 生产采用 fresh cutover:旧 OC 业务数据不迁移、不兼容；只保全 Hermes 启动所需的 provider-native config/profile/session/cron/credential 资产。
- Central Desk 作为 Project 之外的 principal-owned 中心文件空间。
- 离机备份与空根恢复演练按创始人决定延期，保留为 TODO，不阻塞 fresh cutover。

当前唯一实施计划与证据集:

- [Storage Custody 实施规格与执行计划](storage-custody-convergence-spec-and-plan.md)
- [Storage Plane canonical](../design/storage-plane.md)
- [ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md)

旧 Basic Memory 路径的决策史保留在 Git history，不再作为待执行计划。

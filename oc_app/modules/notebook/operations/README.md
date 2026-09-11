# Notebook operations

[notebook-backup.sh](notebook-backup.sh) 是原有双向 Git **同步**，不是独立灾备；本次不改其行为。
灾备声明为 [recovery.json](recovery.json)，由环境既有 Notebook unit 引用，
使用 [OC owner CLI](../../../../storage/storage-ops/backup_oc_owned.py) 的 tree-only sources。
Ops 不解析 Notebook 业务正文、不 pull/rebase live tree，也不备份 Notebook Hermes Home/身份。

独立 `notebook-dr` job 要求显式 root/sources/停写审批；树必须选 owner FileStore lock root，
包括需要恢复的元数据/正文，排除锁文件须附 reason；不得以全 `.oc-storage` 排除丢弃 owner 元数据。
须人工冻结 Obsidian/SilverBullet/Agent/原有同步所有写者，Ops 不会自动停止或恢复它们。
恢复使用新隔离目标，实际业务/同步重新接通需另行审批。

配置、加密 Git payload、验证级别与限制见 [Ops recovery](../../../../ops/recovery/README.md)。
仅本地普通 Git + GPG fixture 已接；真实网络、LFS/native 外部对象闭包和生产恢复均未放行。
> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# notebook 迁移记录:hermes-home/notebook → one-creator/notebook(独立 repo)

> 2026-06-08 决议:把 notebook 从大脑私人 home(`hermes-home/notebook`)迁出,成为 one-creator 的
> **一级目录 + 独立项目 repo**(`CarterShi01/notebook-manager`),由 notebook-manager profile 维护。

## 为什么

- **入多项目范式**:每项目一个 repo/workspace,由一个身份(profile)维护 —— 符合 CLAUDE.md 的多项目模型。
- **webui 可操作**:notebook 变成可切的 workspace,在 webui 里直接管笔记(以前埋在大脑 home 里切不过去)。
- **热/冷分家**:`hermes-home/memories`(MEMORY/USER)= 大脑热记忆;notebook(独立项目)= 冷知识库
  (素材 `imported-notion/` + 蒸馏 `knowledge/`),由学习回路上浮喂热记忆。边界更清。
- 早有同款范式:`vendor/` `hermes-home/` 都是"one-creator 一级目录 + 自有 gitignored repo"。

## 改了什么

| 项 | 之前 | 之后 |
|---|---|---|
| 物理位置 | `hermes-home/notebook/` | `one-creator/notebook/`(`.gitignore` 加 `/notebook/`) |
| repo | 随 hermes-home → one-creator-notebook | **独立** `CarterShi01/notebook-manager`(SSH) |
| 容器挂载 | `./hermes-home/notebook:/notebook` | `./notebook:/notebook`(**`/notebook` 不变** → 手/SilverBullet/profile cwd 无感) |
| sync | 搭 hermes-home backup cron | **自有** `scripts/notebook-backup.sh`(host SSH;commit→pull rebase→push) |
| 脚本 | 指 `$HERMES_HOME/notebook` | `notebook-fold.sh` 用 `${NOTEBOOK_DIR:-/notebook}`;`notebook-fold-now.sh`/`notion-import.py` 指 `one-creator/notebook` |

**关键:容器对外仍是 `/notebook`** —— 只换了宿主源路径,手、SilverBullet、nginx、profile cwd、`OBSIDIAN_VAULT_PATH=/notebook` 全不动。

## 迁移步骤(安全:先加后删)

1. ✅ `.gitignore` 加 `/notebook/`;复制 `hermes-home/notebook` → `one-creator/notebook`(老的留着,live 不断)。
2. ✅ `git init` + 排除 SilverBullet auth 密钥 + 初始 commit + **SSH push 到 notebook-manager**。
3. ✅ compose 两处挂载切 `./notebook`;脚本路径更新;`notebook-backup.sh` 写好。
4. ⏳ **你:`sudo bash scripts/up.sh` 重启栈**(切换挂载生效)。
5. ⏳ **验证后:删老 `hermes-home/notebook` + 从 hermes-home 取消跟踪**(停止双份备份)。

## sync 说明

- **人写**:Mac Obsidian git 同步到 notebook-manager(Mac 自己的认证)。
- **机器写**:`notion-import.py`(host)、未来 `wiki-fold`(容器写 `/notebook` = host `one-creator/notebook`)。
- **汇聚**:`scripts/notebook-backup.sh`(host SSH)定期 commit+pull rebase+push。手动跑或挂 host crontab
  (如 `*/15 * * * *`);学习回路真正产生机器写之前,频率可低。容器内写入由 host 这条 backup 兜底推送。

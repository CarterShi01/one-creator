# Mac:用 Obsidian 当 notebook 主力编辑器

目标:在 Mac 用 Obsidian 编辑 notebook,与独立的 `oc-notebook-bus` 双向 git 同步;
服务器端 SilverBullet 降为「随时可看的只读 web 窗口」。真相源 = GitHub 仓。

```
Mac Obsidian + Obsidian Git ⇄ GitHub oc-notebook-bus ⇄ 服务器 notebook-backup.sh ⇄ OC_NOTEBOOK_DIR
```

## 为什么这样开(关键)

Notebook 已经是独立小仓。Obsidian 打开的 Vault 根就是 Git 仓根，不再使用
`oc-brain-bus` 的 sparse-checkout，也不把大脑 profile/memory 一起拉到个人设备。

## 步骤

### 1. Clone 独立 Vault
```bash
git clone git@github.com:CarterShi01/oc-notebook-bus.git ~/oc-notebook-bus
```

### 2. Obsidian 打开 clone 根当 vault
Obsidian → "Open folder as vault" → 选 `~/oc-notebook-bus`。Obsidian 的 `.obsidian/`
配置应保持在仓库 `.gitignore` 中，不进入共享知识正文。

### 3. 装 Obsidian Git 插件 + 配置
Settings → Community plugins → 搜 "Obsidian Git" → 安装启用。建议设置:
- **Commit-and-sync interval**:15 分钟(初期与服务器节奏一致,减少频繁提交)
- **Pull on startup**:开(开 Obsidian 先拉手/服务器的改动)
- **Push on commit-and-sync**:开

### 4. 验证闭环
- Obsidian 改一条 → 等一个 interval → 看 GitHub 出现；服务器下一轮 cron 后会进入
  `OC_NOTEBOOK_DIR`，Cockpit 刷新后可读。
- 反向:在 Cockpit 的「知识 → 笔记 → 笔记管理」让 Notebook Hermes 写一条笔记 →
  服务器至多 15 分钟后推到 GitHub，Obsidian 下次 15 分钟同步拉到。

## 服务器端(已落地,无需在 Mac 做)
- `oc_app/modules/notebook/operations/notebook-backup.sh`:由 Notebook Module 拥有，针对
  `OC_NOTEBOOK_DIR` 双向同步
  (commit → rebase pull → push),冲突 abort+报警。
- `ops/deploy/reconcile_host_cron.py`:只负责在 OC host 注册每 15 分钟运行一次的 cron；
  不拥有同步规则。
- 外部 Notebook Agent 不挂载 Vault，只通过 OC MCP 打开 provider-neutral 的 `notebook`
  Role；编辑 Profile 和模型纪律由 Agent 自己持有，不再由 Core 的
  `team/notebook-editor` surface 提供。写完不会即时运行 Git。
- `docker-compose.yml`:SilverBullet 加 `SB_READ_ONLY=1`,常驻只读;`notebook.enjoyapier.cloud` 可看不可编辑。

## 冲突
你(Obsidian)和手同改同一文件才会冲突,很罕见。
- 服务器端:backup.sh 检测到 rebase 冲突 → abort + 在 cron 日志报警,本地提交保住。
- Mac 端:冲突显示在 Obsidian 左侧 Source Control 视图,手动解。

## 移动端

独立小仓已经消除了旧大仓+sparse-checkout 的限制；移动端是否启用 Obsidian Git，仍应先用当前
Vault 做一次 pull/commit/push 与冲突恢复验证。

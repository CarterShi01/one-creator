# Mac:用 Obsidian 当 notebook 主力编辑器

目标:在 Mac 用 Obsidian 编辑 notebook,与 `one-creator-notebook` 双向 git 同步;
服务器端 SilverBullet 降为「随时可看的只读 web 窗口」。真相源 = GitHub 仓。

```
Mac Obsidian + Obsidian Git ⇄ GitHub one-creator-notebook ⇄ 服务器 hermes-home/backup.sh ⇄ 手(CC)直读 /notebook
```

## 为什么这样开(关键)

`one-creator-notebook` 仓 = **整个大脑 home**(memories/cron/profiles/SOUL…),
notebook 只是其中一个**子目录**。而 Obsidian Git 插件要求 **vault 根 = git 仓根**。
解法:**sparse-checkout 只取出 `notebook/`** + **把 clone 根当 vault 开**。
- vault 根 = 仓根 → 插件正常工作(自动 commit/pull/push、冲突在 Source Control 视图可见)。
- sparse → Obsidian 只看到 `notebook/`,大脑其余文件不落地、不显示。
- 桌面版 Obsidian Git 用**系统 git 二进制** → sparse-checkout / rebase / 凭证 全部原生支持。

> ⚠️ 仅限**桌面**。移动端 Obsidian Git 退回 isomorphic-git(无 sparse、仓大易崩),
> 不适合这个大仓。要移动端编辑,得另把 notebook 拆成独立小仓(见文末)。

## 步骤

### 1. 稀疏 clone(只取 notebook)
```bash
git clone --filter=blob:none --sparse \
  https://github.com/CarterShi01/one-creator-notebook.git ~/one-creator-notebook
cd ~/one-creator-notebook && git sparse-checkout set notebook
```

### 2. Obsidian 打开 clone 根当 vault
Obsidian → "Open folder as vault" → 选 `~/one-creator-notebook`(**根**,不是 notebook 子目录)。
顶层会看到一个 `notebook/` 文件夹,笔记在它下面。Obsidian 的 `.obsidian/` 配置落在
vault 根,被大脑仓 `.gitignore`(default-deny)自动忽略,不会污染备份。

### 3. 装 Obsidian Git 插件 + 配置
Settings → Community plugins → 搜 "Obsidian Git" → 安装启用。建议设置:
- **Commit-and-sync interval**:2~10 分钟(自动 add+commit+pull+push)
- **Pull on startup**:开(开 Obsidian 先拉手/服务器的改动)
- **Push on commit-and-sync**:开

### 4. 验证闭环
- Obsidian 改一条 → 等一个 interval → 看服务器 `hermes-home/notebook/` 或 GitHub 出现。
- 反向:让手在服务器写一条 notebook → Obsidian 下次 pull 拉到。

## 服务器端(已落地,无需在 Mac 做)
- `hermes-home/scripts/backup.sh`:双向同步(commit → rebase pull → push),冲突 abort+报警。
- `docker-compose.yml`:SilverBullet 加 `SB_READ_ONLY=1`,常驻只读;`notebook.enjoyapier.cloud` 可看不可编辑。

## 冲突
你(Obsidian)和手同改同一文件才会冲突,很罕见。
- 服务器端:backup.sh 检测到 rebase 冲突 → abort + 在 cron 日志报警,本地提交保住。
- Mac 端:冲突显示在 Obsidian 左侧 Source Control 视图,手动解。

## 未来想要移动端编辑?
把 notebook 拆成**独立小仓**(从 hermes-home 抽出,或做成 submodule),
服务器 backup.sh 分两条流。那样移动端 Obsidian Git(isomorphic-git)也扛得住,
且 clone 即 vault、无需 sparse。本轮不做 —— 等真有移动需求再说。

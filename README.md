# One-Creator — glue-shell

一人公司的 AI 操作系统:不造轮子,只做一层薄 glue,把 **Hermes(大脑)+ hermes-webui(看板)
+ CLIProxyAPI(推理 router)+ Claude Code(第一只手)** 缝起来。大脑记忆落 `hermes-home`(原生
home,git 备份到 one-creator-notebook)。工作原则见 `CLAUDE.md`。

---

## 钉死的版本(glue-only:不改上游,只 build/pin)

| 组件 | 来源 | 钉法 | 值 |
|---|---|---|---|
| Hermes Agent | fork `github.com/CarterShi01/hermes-agent`（上游 `NousResearch/hermes-agent`） | git commit | `c6501c0f492c73313648df23417e9297cf91f868` |
| hermes-webui | fork `github.com/CarterShi01/hermes-webui`（上游 `nesquena/hermes-webui`） | git commit | `4baa26bb5b79dab38134eb1695f7b3d3b1e87831` |
| CLIProxyAPI | Docker Hub `eceasy/cli-proxy-api` | image digest | `sha256:f204cbf810cf1140bb8cf1fd114ad05306bd78b564a3388891b12a3f18f4afe3` |

Hermes 与 hermes-webui 从 `vendor/` 下的源码 **build**;CLIProxyAPI 用钉 digest 的预构建镜像。
两个上游已 fork 到自己名下做 durability(上游消失也不影响构建):`origin`=自己的 fork、`upstream`=社区。

### 准备 vendor/(若是新检出本仓库)

```bash
mkdir -p vendor
git clone git@github.com:CarterShi01/hermes-agent.git vendor/hermes-agent
git -C vendor/hermes-agent remote add upstream https://github.com/NousResearch/hermes-agent.git
git -C vendor/hermes-agent checkout c6501c0f492c73313648df23417e9297cf91f868

git clone git@github.com:CarterShi01/hermes-webui.git vendor/hermes-webui
git -C vendor/hermes-webui remote add upstream https://github.com/nesquena/hermes-webui.git
git -C vendor/hermes-webui checkout 4baa26bb5b79dab38134eb1695f7b3d3b1e87831
```

### 定期跟进社区最新版(升级 = 改钉子,不是自动)

升级是**有意为之**的(钉新 commit → 测 → 提交新钉子),不自动漂移。以 hermes-agent 为例:

```bash
cd vendor/hermes-agent
git fetch upstream                       # 拉社区最新
git log --oneline upstream/main -5       # 挑一个新 commit / release tag
git push origin upstream/main:main       # 把 fork 同步到最新(或用 GitHub 网页 "Sync fork")
git checkout <新-commit-sha>             # vendor 切到新版本(构建用的就是它)
cd ../..
# 改本 README 表格里的 commit 钉子为 <新-commit-sha>
docker compose down && docker volume rm one-creator_hermes-agent-src && ./scripts/up.sh   # ★ 刷新 agent 源码卷,否则 webui 仍用旧源码
# 验证一切正常后,提交 "bump hermes-agent pin -> <sha>"
```

要点:① 先 Sync fork 让 fork 跟上社区,再 checkout 钉新版;② hermes-agent 升级**必须**删 `hermes-agent-src`
卷再起,否则 webui 还在用旧源码;③ 每次升级都更新本 README 的 commit 钉子并提交,保持可复现。

---

## 关键事实(真实上游行为,曾踩过的坑)

1. **hermes-webui 不走 HTTP API**:它把 agent **进程内**跑起来,靠**共享 home(`./hermes-home`)+
   只读挂载 agent 源码(`hermes-agent-src`)**,没有 `HERMES_API_URL`。三服务的「互通」是共享卷/网络。
2. **没有 `/v1/runs/{id}/approval` HTTP 审批端点**:HITL 不靠它。本仓库的"方案选项卡"用 Hermes
   原生 `clarify` 工具(见下「HITL」)。
3. **CLIProxyAPI 自走 OAuth**:`--claude-login` 把订阅凭证存进 `external/router/auths/`,**不 shell `claude`、
   不挂 `~/.claude`**。镜像在 Docker Hub `eceasy/cli-proxy-api`(非 ghcr)。
4. **env 消毒**:大脑(`hermes-home/.env`)**绝不带** `ANTHROPIC_API_KEY/BASE_URL` 等会绕过 router 的键;
   所有 provider 凭证只在 router(`external/router/config.yaml`,gitignore)。
5. **大脑记忆 = `hermes-home/memories/{MEMORY.md,USER.md}`**;`hermes-home` 是 Hermes 的原生 home,
   直接挂宿主目录并就地 git 备份(无 notebook 抽象)。

---

## 启动

前置:Docker + Docker Compose。

```bash
cd one-creator

# 1) 大脑 .env(消毒纪律的落点;大脑侧无需真实 key,key 都在 router)
cp hermes-home/.env.example hermes-home/.env

# 2) router 配置(含真实 provider key;config.yaml 已 gitignore)
cp external/router/config.example.yaml external/router/config.yaml
#    编辑 external/router/config.yaml,把 REPLACE_WITH_*_API_KEY 换成真实 key:
#    - brain-model 默认走 Anthropic 计量 key(claude-sonnet-4-6)—— 大脑要可靠调工具,用强通用模型
#    - 腾讯 LKEAP(tc-code)、OpenAI(gpt-4o)、订阅(claude-sub)为备用通道,可选填

# 3) 对齐宿主 UID/GID(让写回 ./hermes-home / ./brain 的文件归你)
export UID=$(id -u) GID=$(id -g)

# 4) build + 起三服务(两层 build:vendor 基镜像 + CC overlay)
./scripts/up.sh        # 取代裸 `docker compose up -d --build`
```

记忆备份不在这里启动 —— 它是 **Hermes 原生 cron**,首启后在 webui 里建一次(见下「记忆备份」)。

看板:打开 http://127.0.0.1:8787

### 记忆备份:Hermes 原生 cron(无自写 daemon)

备份不靠宿主脚本/systemd,而是 **Hermes 原生 cron 的 no_agent 模式**:一个脚本按时跑、零 LLM、零 token。
脚本 `hermes-home/scripts/backup.sh`(有改动就 commit + push,正常静默)和任务定义 `hermes-home/cron/jobs.json`
都随 notebook 版本化 → **换机器恢复 hermes-home,cron 任务自动回来**。

**一次性设置:**

1. **限权推送凭证**(不用你的主 SSH key):建一个 fine-grained PAT,Repository 只选 `one-creator-notebook`、
   **Contents: Read and write**;给该库开 **append-only**(禁 force-push/删除)。把 home 的 remote 切成它:
   ```bash
   git -C hermes-home remote set-url origin \
     https://x-access-token:<PAT>@github.com/CarterShi01/one-creator-notebook.git
   ```
   (PAT 落在 `hermes-home/.git/config`,`.git` 不进备份;容器内 cron 推送要用。泄露了吊销重发即可。)
2. **建 cron**:在 webui 跟大脑说一句即可 ——
   > 建一个 no_agent 定时任务 `hermes-home-backup`:每分钟运行,script 参数填 `backup.sh`,deliver 用 local,不用 LLM。

   大脑会调 `cronjob(action=create, schedule="* * * * *", script="backup.sh", no_agent=True, deliver="local")`。
   ⚠️ script 只填文件名 `backup.sh` ——Hermes 自动在 `$HERMES_HOME/scripts/` 下找,带 `scripts/` 前缀会变成
   `scripts/scripts/backup.sh` 报 Script not found。

`hermes-home/.gitignore` **默认 deny**:只跟踪 `memories/`(含对话 `runlogs/`)、`cron/`、`plugins/`、`scripts/`、
`config.yaml`/`SOUL.md`;密钥(`.env`)/DB/缓存一律不进 git。

### (可选)接订阅档省钱:`--claude-login`

`brain-model` 默认走 Anthropic 计量 key。想用 Claude 订阅省钱,登录一次(暴露为 `claude-sub` 备用通道):

```bash
# 干净 shell(没设 ANTHROPIC_API_KEY/BASE_URL);无浏览器用 --no-browser + 已映射的 127.0.0.1:54545
docker compose exec cli-proxy-api /CLIProxyAPI/CLIProxyAPI --no-browser --claude-login
curl -s -H "Authorization: Bearer local-router-key" http://127.0.0.1:8317/v1/models   # 核对模型名
```
要让大脑改用订阅,把 `external/router/config.yaml` 里 `brain-model` 的 alias 从 `claude-api-key` 挪到订阅档
(`oauth-model-alias.claude`),再 `docker compose restart cli-proxy-api`。

---

## 验证大脑跑起来

1. **看板能 chat**:http://127.0.0.1:8787 发一句话,大脑(Claude Sonnet,经 router)回复。
   - 报模型/认证错 → router 的 Anthropic key 没填或无效,`docker compose logs cli-proxy-api` 看路由。
2. **记忆落地 + 备份**:发"记住:<某事>"。大脑会主动调 memory 工具写入。宿主查:
   ```bash
   cat hermes-home/memories/USER.md             # 应出现刚记的条目
   git -C hermes-home log --oneline             # 应看到 `backup:` 提交(Hermes cron)并已 push
   ```
3. **对话备份**:`ls hermes-home/memories/runlogs/` 出现对话 transcript(runlog-export 自动抽取)。

跑通链条:**webui chat → 大脑推理(经 router → Anthropic)→ 写 memory / 落 runlog → Hermes cron(backup.sh)git 提交+推送。**

---

## 远程访问:把 enjoyapier.cloud 切到 one-creator

这台 VPS 上已有 **host nginx + Certbot(Let's Encrypt)**,域名 `enjoyapier.cloud`。切到 one-creator =
**改 nginx server block 指向 webui(127.0.0.1:8787)**,复用现有证书,DNS/80/443 已就绪。

> ⚠️ 这是把一个**能在容器内跑 shell、读写 ./hermes-home 和项目目录、烧你订阅/计量额度的 agent**对公网开放。
> 攻进 webui ≈ 该容器的 RCE。爆炸半径限于容器+挂载卷(没挂 docker socket、terminal.backend=local 不碰
> 宿主 root),但仍必须:**强口令**。

```bash
# 1) 设 webui 登录密码(强口令!)
cp .env.example .env        # 编辑 ./.env,填 HERMES_WEBUI_PASSWORD=<强口令>
export UID=$(id -u) GID=$(id -g)
docker compose up -d        # 让密码生效(webui 重建)

# 2) 切 nginx(会让 chat-graph 不再经该域名访问;chatgraph 站点文件保留可回滚)
sudo cp deploy/nginx/enjoyapier.cloud.conf /etc/nginx/sites-available/one-creator
sudo ln -sf /etc/nginx/sites-available/one-creator /etc/nginx/sites-enabled/one-creator
sudo rm -f /etc/nginx/sites-enabled/chatgraph
sudo nginx -t && sudo systemctl reload nginx

# 3) 验证
curl -I https://enjoyapier.cloud      # 应 302 到登录页
```

回滚到 chat-graph:
```bash
sudo ln -sf /etc/nginx/sites-available/chatgraph /etc/nginx/sites-enabled/chatgraph
sudo rm -f /etc/nginx/sites-enabled/one-creator && sudo nginx -t && sudo systemctl reload nginx
```
可选加固:`deploy/nginx/enjoyapier.cloud.conf` 里有 `allow <你的IP>; deny all;` 段,取消注释做 IP 白名单。

---

## 接 Claude Code(第一只手)

大脑把编码任务下派给 Claude Code:用内置 `terminal` 工具跑 `claude`,CC 在容器沙箱里改代码,结果回流 webui。
**不自研 CC 的 skill**——用 Hermes 自带的 bundled `claude-code` skill(`skills/autonomous-ai-agents/claude-code`,v2.2.0,上游维护)。

- **CC 装在两个镜像里**(agent + webui)——webui 跑进程内大脑,terminal 命令在 webui 容器执行(上游 #681)。
- **CC 走你的 Claude 订阅**(凭证拷进容器、存 `CLAUDE_CONFIG_DIR`=`hermes-home/claude-code`,agent/webui 共享)——不经 router。
- CC 只在 `/workspace`(= `oc-hands-workspace`,手的物料区)动手,**绝不碰大脑记忆(hermes-home)**。
- **CC 机制全靠 bundled skill**(`--allowedTools`/`--max-turns`/模式/`--resume`);`hermes-home/SOUL.md` 一条路由把编码任务导向它。
- ⚠️ **别用 `--dangerously-skip-permissions`**:经 Hermes terminal 会被静默打死(exit -1)。用 `--allowedTools "Read,Edit,Bash"`(详见 `docs/hermes-claude-code-pitfalls.md`)。

### 一次性:让容器里的 CC 用上你的订阅(拷宿主凭证,**不要**在容器里 OAuth)

容器内 `claude` 的浏览器 OAuth 在无头 VPS 上走不通(回调够不到容器)+ 首跑卡 onboarding。最稳是把宿主已登录的凭证拷进容器:

```bash
sudo docker compose exec -u root hermes-webui mkdir -p /home/hermeswebui/.hermes/claude-code
sudo docker compose cp ~/.claude/.credentials.json hermes-webui:/home/hermeswebui/.hermes/claude-code/.credentials.json
sudo docker compose cp ~/.claude.json             hermes-webui:/home/hermeswebui/.hermes/claude-code/.claude.json
sudo docker compose exec -u root hermes-webui chown -R 1003:1003 /home/hermeswebui/.hermes/claude-code   # 1003 = 你的宿主 uid
sudo docker compose exec -u root hermes-webui chmod 600 /home/hermeswebui/.hermes/claude-code/.credentials.json

# 验证(-u 1003 非 root;用 --allowedTools):
sudo docker compose exec -u 1003 hermes-webui bash -c 'cd /workspace/demo && claude -p "只回答:add() 是加还是减?别改文件" --allowedTools "Read" --output-format text'
```
凭证落在 `hermes-home/claude-code`(git 忽略),重启不丢、agent 共享;token 到期 CC 自动续。

### HITL:方案决策点 → 选项卡(原生 clarify,按需)

要的 HITL 不是"对每条命令弹 Approve/Deny",而是**有多个方案、取舍值得拍板时,把方案做成可点选项让你选**。
完全靠 Hermes 原生 `clarify` 工具(核心工具默认启用;webui 原生渲染选项卡 `showClarifyCard`,最多 4 项 +
"Other")——**不自研 skill、不改 SOUL、不打补丁**;`clarify` 工具描述本身就管这事。
大脑现在是 **Claude Sonnet**(换脑后已验证能主动调 memory/clarify);明确说"几种做法让我点选"或遇到真分叉时弹卡。

### 未做(后续)
CC 的 `canUseTool` 逐项权限冒泡、`--resume` 续接(state registry)、OpenHands/CrewAI、SilverBullet/CopilotKit。

---

## 目录

**约定:形态进目录,角色进文档。** 顶层按「谁的 + 什么形态(怎么消费)」切,**不**按角色(脑/手/
基础设施)切。原因:角色不物理聚拢 —— 一只「手」天然散在 *源码 + 调用它的 skill + 它干活的 workspace*
三处,装不进一个文件夹;能聚拢的只有「形态」,所以它当目录轴。角色是心智模型,留在 `CLAUDE.md`,不进目录名。

| 桶 | 形态 / 怎么消费 | 例 |
|---|---|---|
| `vendor/` | 第三方 · **源码**(我们 build) | hermes-agent(脑)、hermes-webui(看板) |
| `external/` | 第三方 · **预构建服务**(只配置,不 build) | router(CLIProxyAPI) |
| `hermes-home/` | **大脑运行时**(Hermes 原生 home) | config / SOUL / memories / skills / plugins / cron |
| repo 根:`docker/` `deploy/` `scripts/` | **我们写的** 构建 / 部署 / 胶水 | Dockerfile、nginx、up.sh |
| `oc-hands-workspace/` | **手的产物**(脑之外) | 各项目代码仓 |

> 加新东西时只问一句:**「它是什么形态?」**(源码?预构建服务?大脑运行时?),不问「它是什么角色」。
> 所以不会"来一个三方就建一个一级目录" —— 同形态进同一个桶。

```
one-creator/
  CLAUDE.md                  # 工作原则(每次会话第一道门)
  docker-compose.yml         # 三服务:hermes-agent / hermes-webui(均 build)/ cli-proxy-api(钉 digest)
  external/                  # 第三方·预构建服务(只配置、不 build);host 侧 config/状态
    router/                  # CLIProxyAPI 推理网关(eceasy/cli-proxy-api,钉 digest)
      config.example.yaml    # 入库模板(无密钥);cp 成 config.yaml 填真实 key
      config.yaml            # brain-model→Anthropic · 备用 tc-code/gpt-4o/claude-sub(gitignore)
      auths/  logs/          # OAuth 凭证 / 日志(gitignore)
  hermes-home/               # ★Hermes 原生 home★ 独立 git 仓库 → one-creator-notebook(默认 deny)
    config.yaml              # model→router · approvals.mode · terminal.cwd=/workspace(版本控制)
    SOUL.md                  # 大脑身份 + 路由(编码→claude-code skill)(版本控制)
    .env / .env.example      # env 消毒:.env gitignore · .env.example 版本控制
    plugins/runlog-export/   # 对话 transcript → memories/runlogs
    scripts/backup.sh        # Hermes no_agent cron 调用:commit + push(版本控制)
    memories/  cron/         # 大脑记忆 + 定时任务(版本控制)
  docker/                    # hermes-agent / hermes-webui 的 CC overlay Dockerfile
  deploy/nginx/              # nginx 站点配置
  docs/hermes-claude-code-pitfalls.md
  scripts/                   # up.sh(两层 build)
  vendor/                    # 上游 fork 源码(gitignore,按上面 commit 检出)
```

> 心智模型(详见 CLAUDE.md):**一个常驻 Hermes / 默认一个 profile / 每项目一个 workspace**;
> 大脑全局记忆在 `hermes-home`,每个项目的代码+记忆在它**自己的 repo**(`oc-hands-workspace/<project>/`)。

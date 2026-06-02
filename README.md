# One-Creator — P0 glue-shell

一人公司的 AI 操作系统骨架。本仓库只做 **P0**(奠基文档 §10 第 1/2/5 步 + §11 骨架):
把 **Hermes(大脑)+ hermes-webui(看板)+ CLIProxyAPI(推理 router)** 三个开源件用
compose 连通,记忆落到 `notebook/`(git source of truth)并自动提交。**不含 P1**
(不接 CC SKILL、不接 CrewAI/OpenHands、无自定义 UI)。

设计依据见 `docs/AAAAA_FOUNDING_ARCHITECTURE.md`。

---

## 钉死的版本(glue-only:不改上游,只 build/pin)

| 组件 | 来源 | 钉法 | 值 |
|---|---|---|---|
| Hermes Agent | fork `github.com/CarterShi01/hermes-agent`（上游 `NousResearch/hermes-agent`） | git commit | `c6501c0f492c73313648df23417e9297cf91f868` |
| hermes-webui | fork `github.com/CarterShi01/hermes-webui`（上游 `nesquena/hermes-webui`） | git commit | `4baa26bb5b79dab38134eb1695f7b3d3b1e87831` |
| CLIProxyAPI | Docker Hub `eceasy/cli-proxy-api` | image digest | `sha256:f204cbf810cf1140bb8cf1fd114ad05306bd78b564a3388891b12a3f18f4afe3` |

Hermes 与 hermes-webui 从 `vendor/` 下的源码 **build**;CLIProxyAPI 用钉 digest 的预构建镜像。
两个上游已 fork 到自己名下做 durability（上游消失也不影响构建)：`origin`=自己的 fork、`upstream`=社区。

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

### 定期跟进社区最新版（升级 = 改钉子，不是自动）

升级是**有意为之**的(钉新 commit → 测 → 提交新钉子),不自动漂移。以 hermes-agent 为例:

```bash
cd vendor/hermes-agent
git fetch upstream                       # 拉社区最新
git log --oneline upstream/main -5       # 挑一个新 commit / release tag
git push origin upstream/main:main       # 把 fork 同步到最新(或用 GitHub 网页 "Sync fork")
git checkout <新-commit-sha>             # vendor 切到新版本(构建用的就是它)
cd ../.. 
# 改 README 上面表格里的 commit 钉子为 <新-commit-sha>
docker compose build hermes-agent        # 重建镜像
docker compose down && docker volume rm one-creator_hermes-agent-src && docker compose up -d   # ★ 刷新 agent 源码卷(见 compose 注释,否则 webui 仍用旧源码)
# 验证一切正常后,提交"bump hermes-agent pin -> <sha>"
```

要点:① 先 `Sync fork` 让你的 fork 跟上社区,再 `checkout` 钉新版;② hermes-agent 升级**必须**删 `hermes-agent-src` 卷再起,否则 webui 还在用旧源码(见 docker-compose.yml 卷注释);③ 每次升级都在 README 表格里更新 commit 钉子并提交,保持可复现。

---

## 与奠基文档的关键出入(已按真实上游修正)

核实三个上游仓库后,以下几处与 `docs/` 的设计假设不符,本 P0 **以上游为准**:

1. **hermes-webui 不走 HTTP API**:它把 agent **进程内**跑起来,靠**共享 `~/.hermes` 卷 +
   只读挂载 agent 源码**,没有 `HERMES_API_URL`。所以三服务的「互通」是共享卷,不是文档图里的
   ①HTTP/SSE。compose 骨架照抄上游 `docker-compose.two-container.yml`。
2. **没有 `/v1/runs/{id}/approval` HTTP 审批端点**:文档图 B 的 HTTP 审批闭环不存在。
   但 **`approvals.mode: manual` 是真实 config 字段**(`brain/hermes.config.yaml`),审批在
   webui/CLI/messaging 层弹出 —— 与文档意图一致。(P0 本就不做第 4 步 HITL 闭环。)
3. **CLIProxyAPI 自走 OAuth**:它**不 shell `claude`/`codex`、不挂 `~/.claude`**,而是用自己的
   OAuth 登录(`--claude-login`),凭证存进 `router/auths/`。镜像在 Docker Hub `eceasy/cli-proxy-api`
   (非 ghcr)。
4. **env 消毒落点**:文档讲的「claude CLI 被 `ANTHROPIC_API_KEY` 劫持」是 shell-out 接法的根因;
   本架构 OAuth 由 router 持有,所以消毒落在 **①大脑别带绕过 router 的键**(见 `brain/.env.example`)
   + **②做 `--claude-login` 的那个 shell 要干净**。
5. 真实记忆路径是 `$HERMES_HOME/memories/{MEMORY.md,USER.md}`;配置文件是 `config.yaml`
   (非 `hermes.config.yaml`)。本仓库把 `brain/hermes.config.yaml` 挂到容器的 `config.yaml`,
   把 `./notebook` 挂到 `memories/` —— 于是 §6 的 notebook 根目录天然对齐 Hermes 记忆。

---

## 启动

前置:Docker + Docker Compose。

```bash
# 0) 进入仓库根
cd one-creator

# 1) 准备大脑 .env(主要是消毒纪律的落点;P0 大脑侧无需真实 key)
cp brain/.env.example brain/.env

# 2) 准备 router 配置(含真实 provider key;config.yaml 已 gitignore)
cp router/config.example.yaml router/config.yaml
#    编辑 router/config.yaml,把 REPLACE_WITH_*_API_KEY 换成真实 key:
#    - 腾讯 LKEAP(brain-model 的活跃后端,base-url=.../plan/v3,model=tc-code-latest)
#    - OpenAI / Anthropic 为备用通道,可选填。
#    先不填也能起,只是 chat 拿不到模型回复。

# 3) 对齐宿主 UID/GID(让写回 notebook/ 的文件归你)
export UID=$(id -u) GID=$(id -g)

# 4) build + 起三服务(两层 build:vendor 基镜像 + CC overlay,见 scripts/up.sh)
./scripts/up.sh        # 取代裸 `docker compose up -d --build`

# 5) 启动 notebook 自动提交(临时:前台/后台跑;持久化见下方 systemd)
./glue/git-autocommit-hook/notebook-autocommit.sh &
```

看板:打开 http://127.0.0.1:8787

### notebook 自动提交的持久化(systemd,推荐)

`nohup &` 重启就没了。VPS 不稳 → 用 systemd 让它开机自启、崩溃自重启,并自动 push 到
GitHub 备份(SSH,免凭证):

```bash
sudo cp deploy/systemd/oc-notebook-autocommit.service /etc/systemd/system/
sudo systemctl daemon-reload
pkill -f notebook-autocommit.sh 2>/dev/null   # 停掉手动实例,避免双跑
sudo systemctl enable --now oc-notebook-autocommit.service
journalctl -u oc-notebook-autocommit -f        # 看 committed / pushed 日志
```

notebook 远程 = `git@github.com:CarterShi01/one-creator-notebook.git`(private)。
钩子检测到 `origin` 就在每次提交后 best-effort `git push`;失败不影响本地提交,下次改动重试。

### 接订阅档(省钱档,需要你本人交互式 OAuth —— 这一步我不能替你做)

router 的「订阅档」要用你的 Claude 订阅登录一次。**在干净的 shell 里**(确保没设
`ANTHROPIC_API_KEY`/`ANTHROPIC_BASE_URL`)运行:

```bash
# 无浏览器环境用 --no-browser,会打印一个 URL 让你在本机浏览器打开;
# 回调走已映射的 127.0.0.1:54545。
docker compose exec cli-proxy-api /CLIProxyAPI/CLIProxyAPI --no-browser --claude-login
```

凭证落到 `router/auths/`(已 gitignore)。登录后核对真实模型名并对齐 alias:

```bash
curl -s -H "Authorization: Bearer local-router-key" http://127.0.0.1:8317/v1/models
```

若返回的订阅档模型 id 不是 `claude-opus-4-6`,改 `router/config.yaml` 的
`oauth-model-alias.claude` 左键,使其 alias 到 `brain-model`(`brain/hermes.config.yaml`
的 `model.default` 也叫 `brain-model`),然后 `docker compose restart cli-proxy-api`。

---

## 验证大脑跑起来(P0 验收 = §10 跑通的子集)

1. **看板能 chat**:http://127.0.0.1:8787 发一句话,大脑(经 router)回复。
   - 若回复报模型/认证错 → 多半是 router 还没 `--claude-login` 或 LKEAP key 没填,
     `docker compose logs cli-proxy-api` 看路由。
2. **记忆落到 notebook**:告诉它一件该记住的事,例如
   *"记住:我偏好简洁回复"*。Hermes 会用 memory 工具写入。在宿主查:
   ```bash
   git -C notebook log --oneline        # 应看到 autocommit 提交
   cat notebook/USER.md                 # 或 MEMORY.md —— 应出现刚记的条目
   ```
3. **被 git 提交**:上面的 `git -C notebook log` 里出现 `notebook: autocommit <时间>`
   即闭环成立 —— 大脑记忆已版本化、可迁移、主权在你。

跑通链条:**webui chat → Hermes 推理(经 router 订阅/计量)→ 写 memory → 落 notebook → 自动 git 提交。**

---

## 远程访问:把 enjoyapier.cloud 切到 one-creator

这台 VPS 上已有 **host nginx + Certbot(Let's Encrypt)**,域名 `enjoyapier.cloud` 当前指向
chat-graph。切到 one-creator = **只改 nginx 的 server block 指向 webui(127.0.0.1:8787)**,
复用现有证书(自动续期),DNS/80/443 已就绪、无需动防火墙。

> ⚠️ 这是把一个**能在容器内跑 shell、读写 ./notebook、烧你订阅额度的 agent**对公网开放。
> 攻进 webui ≈ 拿到该容器的 RCE + 你的 Claude 订阅。爆炸半径限于容器+挂载卷(没挂 docker socket、
> terminal.backend=local 不碰宿主 root),但仍必须:**强口令 + 保持 `approvals.mode: manual`**。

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
curl -I https://enjoyapier.cloud      # 应 200/302 到 webui;浏览器打开会要密码
```

回滚到 chat-graph:
```bash
sudo ln -sf /etc/nginx/sites-available/chatgraph /etc/nginx/sites-enabled/chatgraph
sudo rm -f /etc/nginx/sites-enabled/one-creator
sudo nginx -t && sudo systemctl reload nginx
```

可选加固:`deploy/nginx/enjoyapier.cloud.conf` 里有 `allow <你的IP>; deny all;` 段,取消注释做 IP 白名单。

## 接 Claude Code(第一只手,§10.3)

大脑(Hermes)把编码任务下派给 Claude Code:用内置 `terminal` 工具跑 `claude`,CC 在容器沙箱里改代码,结果回流 webui。
**不自研 CC 的 skill**——用 Hermes 自带的 bundled `claude-code` skill(`skills/autonomous-ai-agents/claude-code`,v2.2.0,上游维护)。

关键设计:
- **CC 装在两个镜像里**(agent + webui)——webui 跑进程内大脑,terminal 命令在 webui 容器执行(上游 #681)。
- **CC 走你的 Claude 订阅**(凭证拷进容器、存 `CLAUDE_CONFIG_DIR`=hermes-home 卷,agent/webui 共享)——**不经 router**;router 只管大脑。
- CC 只在 `/workspace`(= `oc-hands-workspace`,手的物料区)动手,**绝不碰 notebook**。
- **CC 机制全靠 bundled skill**(正确的 `--allowedTools`/`--max-turns`/PTY·print 模式/`--resume`);`brain/SOUL.md` 一条路由把编码任务导向它(大脑不自己写代码)。
- ⚠️ **别用 `--dangerously-skip-permissions`**:经 Hermes 的 terminal 调用会被安全策略静默打死(exit -1)。用 `--allowedTools "Read,Edit,Bash"`(详见 `docs/hermes-claude-code-pitfalls.md`);bundled 已用对。

### 一次性:让容器里的 CC 用上你的订阅(拷宿主凭证,**不要**在容器里 OAuth)

容器内 `claude` 的浏览器 OAuth 在无头 VPS 上走不通(回调要 `localhost:端口`,你的浏览器够不到容器),
而且首跑会卡在 onboarding。最稳的办法是把**宿主已登录的凭证**拷进容器(就一份 token、不算二次登录):

```bash
sudo docker compose exec -u root hermes-webui mkdir -p /home/hermeswebui/.hermes/claude-code
# OAuth token + 账号/onboarding 配置,两个都要拷:
sudo docker compose cp ~/.claude/.credentials.json hermes-webui:/home/hermeswebui/.hermes/claude-code/.credentials.json
sudo docker compose cp ~/.claude.json             hermes-webui:/home/hermeswebui/.hermes/claude-code/.claude.json
sudo docker compose exec -u root hermes-webui chown -R 1003:1003 /home/hermeswebui/.hermes/claude-code   # 1003 = 你的宿主 uid
sudo docker compose exec -u root hermes-webui chmod 600 /home/hermeswebui/.hermes/claude-code/.credentials.json

# 验证(-u 1003 非 root;用 --allowedTools,别用 --dangerously-skip-permissions):
sudo docker compose exec -u 1003 hermes-webui bash -c 'cd /workspace/demo && claude -p "只回答:add() 是加还是减?别改文件" --allowedTools "Read" --output-format text'
```

凭证落在 `CLAUDE_CONFIG_DIR`(hermes-home 卷),重启不丢,agent 容器共享同一份。token 到期 CC 自动用 refresh token 续。

### 验收(demo:让大脑派 CC 修一个 bug)

`oc-hands-workspace/demo/app.py` 里 `add()` 把相加写成了相减。webui 里发:
> 用 claude-code 把 /workspace/demo 里 app.py 的 add() bug 修好,并跑 test_app.py 验证。

预期链路:SOUL 把任务路由到 bundled claude-code skill → `terminal` 跑 `claude`(在 /workspace/demo,
`--allowedTools`)→ CC 改 `a-b`→`a+b`、测试通过 → 结果回报 webui。
宿主查:`cd ~/oc-hands-workspace/demo && git diff`(CC 的改动)+ `python3 -m pytest -q`。

### §10.4 HITL:方案决策点 → 选项卡(原生 clarify,按需)

要的 HITL 不是"对每条命令弹 Approve/Deny",而是**有多个方案、取舍值得拍板时,把方案做成可点选项让你选**。
这**完全靠 Hermes 原生 `clarify` 工具**(核心工具默认启用;webui 原生渲染可点选项卡 `showClarifyCard`,
最多 4 项 + "Other")——**不自研 skill、不改 SOUL、不打补丁**。`clarify` 的工具描述本身就写明
"需要用户在多方案间选 / 有取舍时用它",纪律是开源自带的;**glue-only,不重复造。**

- **按需(已验证)**:想要选项卡,话里要即可(如"几种做法让我点选")→ 大脑用 clarify 弹卡。
- 想让大脑**更主动**(你没明说也在分叉点自己弹):这是模型听话度问题,**正解是换更强的大脑模型(router 层)**,
  而不是手写 prompt 规矩(那会重复 clarify 描述、且易全局乱弹)。当前 tc-code 偏"按需"。

### 不在本步范围
CC 自己的逐项权限询问(canUseTool)冒泡、`--resume` 续接(state registry)、CrewAI/OpenHands。

## 目录

```
one-creator/
  docker-compose.yml         # 三服务(hermes-agent build / hermes-webui build / cli-proxy-api 钉 digest)
  brain/
    hermes.config.yaml       # model→router · approvals.mode=manual · terminal.cwd=/workspace
    .env.example             # env 消毒纪律(cp 成 .env)
  router/
    config.example.yaml      # 入库模板(无密钥);cp 成 config.yaml 填真实 key
    config.yaml              # 双通道:订阅 OAuth + LKEAP/OpenAI/Anthropic 计量(gitignore)
    auths/  logs/            # OAuth 凭证 / 日志(gitignore)
  notebook/                  # ★source of truth★ 独立 git 仓库(§6 骨架)
  glue/
    git-autocommit-hook/notebook-autocommit.sh   # 唯一自写胶水(P0)
  vendor/                    # 上游源码(gitignore,按上面 commit 检出)
  docs/AAAAA_FOUNDING_ARCHITECTURE.md
```

## 不在 P0 范围(P1 起)

接 Claude Code SKILL.md(§10 第 3/4 步)、OpenHands/CrewAI、workmode/state registry、
SilverBullet/CopilotKit。本轮一律不做。

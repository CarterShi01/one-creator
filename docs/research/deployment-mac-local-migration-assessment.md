> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# OC 部署:迁到 Mac 本地 的全方位评估(+ 决策:暂不迁)

> **决策(2026-06)**:**暂不迁移**。原因:OC 必须 **24×7 在线**,而 Mac 本地部署受限于"Mac 睡眠/关机即停 +
> 离开 Mac 够不到"。本文留作评估存档——若将来 always-on 需求改变(如换专用常驻 Mac mini),据此执行。
>
> 背景:很多当前复杂度(桥 / tailnet / cred-copy / 远程附件缺口 / 沙箱网络误判)源于"脑在远端、手与人在本地"
> 这条跨机缝;工具集越多越凸显。迁脑到本地能砍掉这条缝的绝大部分——但代价是放弃 always-on。

## 一、结论速览

| 维度 | 判断 |
|---|---|
| 技术可行性 | **高**(架构已为本地留门) |
| 一次性成本 | **不高**(主要是搬 gitignored 状态 + 核 arm64 镜像),半天~一天 |
| 砍掉的复杂度 | 大(跨机缝的绝大部分) |
| "一键"打包 | 做不到字面一键(密钥不能进 git);**"两条命令 + 一个加密密钥包"**可做、可脚本化 |
| 真·阻碍 | **不是技术,是 always-on / 随时随地可达** ← 本次否决点 |

## 二、为什么架构其实已为 Mac 准备好

| 信号 | 含义 |
|---|---|
| 已是 docker-compose + host bind(`./hermes-home`、`./notebook`) | 迁移 = clone repo + 搬两个目录 |
| 没钉 `platform:` | Mac(arm64)自建镜像原生 arm64,不模拟 |
| `OC_TS_IP` 默认 `127.0.0.1`(`docker-compose.yml` brain-mcp 端口 `${OC_TS_IP:-127.0.0.1}:8930`) | **tailnet 是 opt-in**;Mac 上不设 → brain-mcp 自动落本地。**已为本地设计** |
| 域名/nginx 是 opt-in(只为公网暴露,`deploy/nginx/`) | 本地跳过,用 localhost 端口 |
| `scripts/up.sh` + `scripts/mac/` 已存在 | 早有 Mac 预案痕迹 |

## 三、迁移会消灭的复杂度(当前痛点)

- ❌ **tailnet**(brain↔CC):`OC_TS_IP` 不设 → 127.0.0.1。
- ❌ **cred-copy 黑魔法**:Mac 本机就有 `~/.claude` 凭证,不用从宿主拷(见 [[hand-claude-code-auth-via-cred-copy]] 那套 workaround 失去存在意义)。
- ❌ **远程附件缺口**:本地文件系统直接读(`kanban_attachment_get` 对本地变冗余,留着无害)。
- ❌ **claude-user 沙箱网络误判**(头号坑):本地测无此问题。
- ❌ **本地手的 bridge-socat 中继**。

> 你感受到的复杂度,绝大部分是"脑在远端、手/你在本地"的跨机缝。脑搬本地,这条缝消失。

## 四、迁移成本(一次性 + 长期)

| # | 成本 | 量级 |
|---|---|---|
| 1 | 搬状态/密钥:`./hermes-home`(gitignored:.env/config.yaml/creds/kanban.db/sessions/profiles/memories)+ `./notebook` repo + `cli-proxy-api/config.yaml`(router key) | tar+传+解,半天内 |
| 2 | 核 arm64 镜像:5 个外部 pinned(尤其 **cli-proxy-api**=router)digest 可能 amd64-only → Rosetta 模拟(能跑、慢);需核/换 arm64 或多架构 digest | 半天,可能换 1-2 tag |
| 3 | clone repo + vendor submodule + notebook repo | 自动,几分钟 |
| 4 | 配置微调:不设 OC_TS_IP、关 nginx/域名、bridge-socat 目标 IP(仅保留 Windows 手时) | 极小 |
| 5 | 长期权衡:Docker Desktop 占 Mac 资源(整栈 10 服务,建议给 Docker ≥8-12GB);**Mac 睡眠/关机=栈停;离开 Mac 够不到** | 持续 ← **本次否决点** |

## 五、关键权衡

| | 远端(现状) | Mac 本地 |
|---|---|---|
| 复杂度 | 高(桥/tailnet/cred/沙箱) | 低 |
| 可达性 | **随时随地** | 仅 Mac 前、开机时 |
| 常驻 | **24×7 always-on** | Mac 睡即停 |
| 资源 | 远端机扛 | 占工作 Mac |

⚠️ **混合现实**:即便迁脑,真·远程手(Windows VPS 跑微信/中国平台,无 Mac 等价物)**仍需 tailnet**。迁脑简化的是
**开发主回路(脑↔本地 CC 手)**,不消灭"为那些平台养 Windows"的复杂——那是平台决定的。

## 六、"一键打包"的真实形态

- **代码:能全自动** —— `git clone --recurse-submodules` + `docker compose build` + `up.sh`。
- **状态/密钥:不能进 git** —— 故真实形态 = **两条命令**:
  1. 远端 `migrate-bundle.sh` → 把 gitignored 状态(hermes-home 密钥/db/sessions、router config、.env)打成加密 tar。
  2. Mac `mac-up.sh` → clone+submodule + 解 bundle + 确保 OC_TS_IP 空 / nginx 关 + `docker compose up`。
- → "一键"做不到(密钥须带外传,这是安全特性);**"两条命令、半天内迁完"完全可做、可脚本化复用**。

## 七、执行建议(若将来迁)：分层,先迁核心 4 件

整栈 10 服务里,**核心脑只要 4 个**:`hermes-agent` + `brain-mcp` + `hermes-webui` + `cli-proxy-api`(router)。
其余(n8n / playwright-mcp / lark-mcp / silverbullet / bridge-socat)按需再加。

→ 先迁核心 4 件(轻、快、覆盖 90% 脑+webui 体验),通了再决定 notebook/n8n/Windows 手是否搬。首迁 ≈ 核 1-2 个
核心镜像 arm64 + 搬 hermes-home + 起 4 容器,**半天可成**。

## 八、条件激活清单（将来决定迁移时一次性产出）

- [ ] `scripts/mac/migrate-bundle.sh`:打包 gitignored 状态(加密 tar)。
- [ ] `scripts/mac/mac-up.sh`:本地一把起(clone+submodule + 解包 + OC_TS_IP-off / nginx-off profile + compose up)。
- [ ] 核 5 个外部镜像 arm64/多架构兼容性(尤其 cli-proxy-api),记录哪些需换 tag。
- [ ] compose 增一个 `mac-local` profile(只起核心 4 件,关 socat/nginx)。

---

**净判断**:迁移技术上廉价且能砍掉跨机复杂度,但与 **24×7 always-on** 硬冲突,故**本次否决**。若未来用一台常驻 Mac mini
专门跑(既本地简单、又 always-on),则按 §七分层迁、§八产出脚本——半天可成。

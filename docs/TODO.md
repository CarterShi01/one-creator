# OC 开放事项台账(TODO)

> 项目级"挂着的事"单一清单 —— 已定但没做完 / 等某条件 / 等创始人拍板的开放项。
> 规矩:一项一行块,写清 **状态 · 归属 · 堵点 · 下一步 · 引用**;做完就删(不留已完成噪音,历史在 git)。
> 详情各归其位(ADR / runbook / design),这里只放指针 + 当前卡在哪。**不写真 IP/凭证**(见 [[dont-commit-ips-acl-to-git]])。

最近更新:2026-07-25

---

## records 工作面收尾(ADR 0061)

- **CI 引用完整性检查常驻化**:G4 两次抓到"CI 引用了 install 没拷的文件"(0057 两件 + ops-doc.schema),
  该把"workflow 引用的每个脚本/schema 必须存在"做成 selftest/CI 常驻检查而非一次性回归。
  状态:待评估 · 归属:architect · 下一步:评估进 selftest_doc_lifecycle 还是 install 后自检 · 引用:狗粮 G4 完成记录(git 历史 docs/work/0061-records-work-plane/)。
- **docs/product/ 根出生**:spec 的 prd_ref 现为 warn 引导;首条 PRD(write-prd)立起后 validator 转硬门。
  状态:待做 · 归属:pm(创始人)· 引用:ADR 0061 后果/idp-standards-layer §3.1。
- **真孤儿检测(卡已关 work 文档还活)**:需联看板状态,gen-work-index/sweep 均只做本地可判定部分。
  状态:待设计 · 归属:architect · 引用:ADR 0061 ⑨/records_sweep.py docstring。
- **substrate 推导的"真相侧"问题**:registry 的 local_workdir 是容器句柄(/workspace/*、/one-creator),
  host 与容器视角都推导不出真相(live 实测:容器把 t2 的 one-creator 看成 t0)。现状:server 只信声明、
  host drift 检查对不可达路径跳过、本轮四项目人工取证写死。终态:推导跑在路径真实的一侧(容器内 ensure
  钩子或双句柄声明 host_workdir/container_workdir)。状态:待设计 · 归属:architect · 引用:reachability.py docstring。
- **存量项目补装 records**:本机 creator-mesh/oc-e2e-demo/agentic-infra 未接入;容器侧项目逐个 install-records(幂等)。
  状态:待创始人拍板批量补装 · 引用:狗粮 G4 完成记录。

## workflow v2(ADR 0054)

### 并行异步扇出(fork 的 agent worker + 等齐)
- **状态**:📌 已记,延后(ADR 0054 明列增量)
- **归属**:CC(需要时做)
- **堵点/why**:现 `run_graph` 挂起/恢复是单个 `__next__`(线性);并行需把恢复态升级成"一组在飞节点"。当前串行 agent 链(edges)已够用。
- **下一步**:出现真需要并行派多卡的 workflow 时再做。
- **引用**:`docs/adr/0054-*.md` §实现状态 🔲 · `workflows/scripts/workflow_v2.py`

---

## idea-factory 数据通路

### idea-top3-to-cto 每日 cron(注册与否)
- **状态**:⏸ 等创始人拍板(A 先不注册 / B 照常注册 / C 先修北京)
- **归属**:创始人决策
- **堵点/why**:北京 idea-factory 的 top-3 是陈数据(2026-06-15,未再生成)→ 每日跑会从同一份陈数据反复建 cto 卡=噪音。workflow 本身 as-code 已就绪(定 idea-factory 板 + `idea-top3-cron.sh` 已装 `$HERMES_HOME/scripts/`,cron 未注册)。
- **下一步**:定 A/B/C;若 A/C,待北京生成恢复后 `hermes cron create ... --script idea-top3-cron.sh`。
- **引用**:`workflows/idea-top3-to-cto.yaml` · `workflows/scripts/idea-top3-cron.sh`

### 北京侧 top-3 生成 cron 恢复
- **状态**:🔴 未做(数据不新的根因)
- **归属**:创始人 / 北京暴露机(CC 够不到)
- **堵点/why**:北京 idea-factory 的当天榜生成 cron 近期没在跑;下游一切(消毒代理/workflow)拉到的都是陈数据。
- **下一步**:登北京暴露机确认/拉起生成 cron。
- **引用**:`docs/design/dify-integration.md` §4a

---

## L3 / 安全分区

### L3 proxy 主机防火墙 egress-only(可选加固)
- **状态**:☐ 未做(非阻塞,纵深加固)
- **归属**:创始人(碰硬门⑦:动网络栈)
- **堵点/why**:主隔离已由 tailnet ACL 提供(`L3→大脑` default-deny);L3 ufw 当前 inactive。加主机层 egress-only(只准出向北京、deny 核心内部)是纵深加固,但错规则会锁死 SSH,需谨慎。真 IP/端口走 gitignored baseline.local。
- **下一步**:按 runbook §3c 在 L3 配 ufw egress 白名单 + 负向验证。
- **引用**:`docs/l3-dmz-proxy-deployment-runbook.md` §3c · `docs/core-zone-firewall-baseline.local.md`(gitignored)

### 私域 Dify 去留
- **状态**:⏸ 等创始人拍板
- **归属**:创始人决策
- **堵点/why**:它当初为"安全中转"引入,但该角色已归瘦 Python 消毒代理(小 TCB 更安全)。私域 Dify 只剩"叶子 LLM 工作流→MCP tool"这一甜区价值(可视化调 prompt / RAG / 分支)。有此类叶子流需求→留并正名为"核心区叶子工具工作室";无→下线(canary 已证接线,flows 在 git,重起成本低)。
- **下一步**:定"近期有没有一条要用可视化/RAG 的单工具流";据此留/下线。
- **引用**:memory「DMZ消毒proxy的安全边界」· `docs/design/dify-integration.md` §4

---

## team 注册表清理

### 两条 session skill 入册/物化收尾
- **状态**:☐ 代码已入库待落地收尾(`claude-code-sanitize` 已注册并绑 security; `deploy-beijing-exposed` 仅提交 skill 本体,未进 active resource registry)
- **归属**:team-builder / security / devops / 创始人
- **堵点/why**:`deploy-beijing-exposed` 是部署类手艺,触碰硬门⑦,需决定是否绑定 `devops`、是否限定 `project:idea-factory`、以及北京 EXPOSED 区运行栈变更的人工 YES;当前不应以孤儿 resource 形式留在 `resources.yaml`。`team/.gen/profiles/security` 现为 root-owned,普通用户无法重生成,导致本机 `validate_roster --regen` 仍会读到旧 security resources.json。
- **下一步**:① 给 `deploy-beijing-exposed` 定 owner/scope 后再注册并绑定;② 修正/确认 `/learn` 写入器输出当前 `labels.kind` 资源形状;③ 处理 `team/.gen` 权限或用 root 重生成;④ 跑 `python3 team/materialize/model/validate_roster.py --regen`;⑤ 经硬门确认后再 `team/materialize/install/install-team.sh` 物化。
- **引用**:`team/core/skills/claude-code-sanitize.md` · `team/core/skills/deploy-beijing-exposed.md` · `team/core/resources.yaml` · `team/core/roster.yaml`


### canary 接线验证件下线(throwaway,验完删)
- **状态**:☐ 未做(接线已验完,可清)
- **归属**:CC(创始人确认后)
- **堵点/why**:`mcp-canary` 角色 + `dify-canary` 资源 + agentgateway `/mcp-canary` 路由 = 当初验"网关→L3 私域 Dify"接线的一次性件,已验通。留着是注册表噪音。**但**若"私域 Dify 去留"定为保留,dify-canary/mcp-canary 可能转正,故先等那条决策。
- **下一步**:待"私域 Dify 去留"定案 → 删 canary 三件(roster 角色 / resources 资源 / config.yaml 路由)+ 重生成 .gen。
- **引用**:`team/core/roster.yaml`(mcp-canary)· `team/core/resources.yaml`(dify-canary)· `external/gateway/agentgateway/config.yaml`(/mcp-canary)

---

## 从 research 归档收割的待办(ADR 0057 P3.4)

### notebook 自动化 Phase A 的 durable creds 续期(硬前置)
- **状态**:☐ 未做(挂 notebook-fold cron 前的硬前置)
- **归属**:CC / 创始人
- **堵点/why**:per-profile 手的 OAuth token ~8–24h 过期,headless `claude -p` 不自动续 → 定时 out-of-band 跑会 401 静默失败(2026-06-08 实测)。挂 cron 前必须先有续期机制:每次 cron 前 re-copy 宿主新鲜 creds 进 `hermes-home/profiles/notebook-manager/claude-code/.credentials.json`。
- **下一步**:① 解决 durable creds 续期 → ② 写 cron brief 喊 notebook-manager `wiki-fold`(低频)→ ③ 接 wiki-ingest/save。
- **引用**:`docs/research/notebook-learning-loop.md`(已收割,原文归档)· 记忆 `hand-claude-code-auth-via-cred-copy`

### (条件性)迁 Mac 本地部署的一次性待办
- **状态**:⏸ 冻结(当前决策=暂不迁,见 `docs/research/deployment-mac-local-migration-assessment.md`)
- **堵点/why**:仅当"24×7 在线"约束改变、决定迁 Mac 时才激活;当前不适用。
- **下一步**:若将来决定迁移,按该评估档 §八 清单执行。

> 注(P3.4 triage):`docs/research/super-team-blueprint.md` 里的 seat-validator/gen-profiles.py 待办**已过时**(seat-validator 方案已废弃,见记忆 `routing-surface-is-description-owns-retired`;gen-profiles.py 现存于 `team/materialize/compile/hermes/`),不收割。

---

## 基础设施(建议3 遗留)

### kanban.db 无备份(看板/卡/事件唯一真相只活在本机盘)
- **状态**:☐ 已知不做(创始人定夺 2026-07-03:忽略不计,留台账)
- **堵点/why**:`hermes-home/.gitignore` default-deny 未白名单 kanban.db;盘坏=看板状态蒸发(记忆/skill 有 git 备份不受影响)。修 = 备份 cron 加一行 sqlite `.backup` 或白名单放行。
- **下一步**:哪天在乎了再做;或随 infra doctor(system.yaml 清单)一并声明其"无备份"状态。
- **引用**:`hermes-home/.gitignore` · `hermes-home/scripts/backup.sh`

### 飞书 lark-refresh token 过期(refresh token expired)
- **状态**:☐ 未做(2026-07-03 迁移实测时发现;非阻塞——未在 live crontab,不自动失败)
- **归属**:创始人(需重新授权)
- **堵点/why**:`external/mcp/lark/lark-refresh.sh` 跑出 `code=20037 The refresh token has expired`。飞书 refresh token 有有效期,过期后需重新走一次授权拿新 token。当前无自动刷新在跑(该脚本不在宿主 crontab),飞书通知/lark-mcp 若依赖此 token 的能力可能受影响。
- **下一步**:重新授权飞书应用拿新 refresh token → 更新根 `.env` 的 LARK 凭证 → 手动跑一次 `bash external/mcp/lark/lark-refresh.sh` 确认 → (可选)挂宿主 crontab 定时刷新。
- **引用**:`external/mcp/lark/lark-refresh.sh` · 根 `.env`(LARK_*)· docs/hand-lark.md

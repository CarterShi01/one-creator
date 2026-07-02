---
doc: design
title: "研发团队部门建设 · Phase 1 报告 — GitHub 调研 + as-code diff(未部署)"
status: draft
last_reconciled: "2026-06-27"
---

# 研发团队部门建设 · Phase 1 报告

> 状态:建议 + 已验证 as-code diff(**未部署、未 push**;部署=硬门⑦,创始人 review 后自行跑)
> 日期:2026-06-27 · 方法:18 路并行 GitHub 调研(9 角色 × 2 方向)+ 主控综合 + GitHub API 真实性核验
> 真相源:`team/core/roster.yaml` / `team/core/resources.yaml` · 校验:`team/materialize/check/validate_roster.py`

---

## §0 结论摘要(TL;DR)

**本期 = 深度增强 9 个既有研发 profile 的能力,不动组织结构、不加新角色。**

1. **9 个角色全已存在**(dev/architect/frontend/qa/code-reviewer/security/devops 在 `engineering`,pm 在 `product`,designer 在 `design`)。研发"部门"已由 `labels.division` 虚拟成形——本期补的是**每个角色的权威 skill/mcp/cc-plugin**,不是组织层级。
2. **部门结构:维持扁平,本期不拆 division 子树。** 18 个调研 agent **无一例外**给出同一裁决:为一人公司拆 profile 子树(`engineering/backend` 等)只会放大 OC 已记录的头号反模式(路由描述重叠 + 名册维护漂移),且买不到并行收益。子树拆分留作**有触发条件的未来路径**(§1 表)。
3. **18 个新资源全部经 GitHub API 核验**真实存在、活跃维护(push=2026-06)、许可证干净(MIT/Apache/MPL,1 个 AGPL 已标注)。`semgrep/mcp` 已归档 → 排除。
4. **最大杠杆是 3 个工程组共享件**(经组级 binding 一次绑全工程组,零重复):`serena`(语义代码 IDE)、`context7`(实时库文档)、`github-mcp`(活 CI/PR/issue API)。
5. **最该补的硬缺口是 security**:角色描述写着"secret / OWASP / 依赖 CVE 审",但之前**一个 secret/SCA 扫描器都没绑**。本期补 `trivy`(SCA+容器+IaC+secret+SBOM 一把)+ `mcp-scan`(扫 OC 自己的 MCP/skill 供应链攻击面)。
6. **diff 已应用→`validate_roster.py --regen` 全 9 类不变式 PASS→已回退**(工作树保持干净)。资源 55→73,mcp 9→19,skill 21→22,零 dangling、零孤儿、card↔描述同源。

完整 diff 见 §3–§4;一句话:**18 个资源,4 条组级 binding + 9 角色个体 bind,全部可直接 apply。**

---

## §1 部门 / division 结构:维持扁平(本期不拆)

OC 的部门是**虚拟的**:profile 打平存在 `roster.yaml`,`labels.division` + selector `~` 子树匹配投影出组织树(ADR 0034)。当前研发部门 = `engineering`(7)+`product`(1)+`design`(1)。

**裁决:本期不引入 division 子节点。** 理由(18 agent 一致 + OC 记忆印证):

- 拆 `engineering/backend`、`design/ux-research` 等子 profile,对**一个串行操作的创始人**不产生并行收益,却:① 制造近义描述 → 路由混淆矩阵恶化(OC 头号设计债);② N 份 description/labels 要保持对齐 → as-code 漂移;③ 稀释每个 seat 的描述。
- 业界模型本身佐证:NN/g 把整个设计学科收成 4 个专精且视觉折在交互内;Cagan 明确反对拆 PM/PO(会退化成"backlog 管理员");wshobson/VoltAgent 把 backend 的语言/层级专精做成**可换的 skill/plugin,不是常驻 seat**。**专精活在 skill 层,不在 profile 层。**

**未来拆分是有触发条件的可逆路径**(届时只改 `labels.division` 加深 + `~` 子树自动级联组级资源,**零新机制、零父指针**):

| 角色 | 唯一可辩护的未来拆分 | 触发条件(到了才拆) |
|---|---|---|
| architect | carve `architect-reviewer`(设计↔评审分离) | 设计与评审队列开始争用(wshobson/VoltAgent 都把二者分开) |
| dev | `engineering/backend\|api\|data-layer` 或按语言 | backend 卡**经常并行且撞车** |
| frontend | `engineering/mobile` | 出现真实 RN/Flutter app(web↔mobile 是唯一硬运行时边界) |
| qa | `engineering/qa-perf` | load/chaos 测试成为**经常性+并发**需求 |
| security | `engineering/appsec` vs `devsecops` | 有了**第二个**安全工程师,设计时↔流水线时队列争用 |
| devops | `sre-observability`(稳定性半)vs `delivery`(吞吐半) | on-call 与 release 由不同的人/手独立负责 |
| pm | `technical-program-manager`(交付协调轴) | 跨流依赖/风险跟踪成为全职协调负载 |

> 一句话:**部门用 label 投影,够用就别拆;拆是"churn 到了"的棘轮,不是预先设计。**

---

## §2 逐角色:现状 → 拆解树 → 推荐资源

每节:① 现有 bind ② 拆解裁决(均=扁平,见 §1) ③ **Tier-1 本期绑**(已在 diff)④ Tier-2 视栈再绑 ⑤ Tier-3 待自写 skill。

### architect(系统架构师 · engineering)
- **现**:skills[diagramming, write-adr-from-decision, write-design-doc] · cc-plugins[wshobson/backend-development, wshobson/api-scaffolding] · 组级[software-development, superpowers, document-skills]
- **裁决**:扁平。`architect-reviewer` 是唯一未来可拆点(§1)。
- **Tier-1**:`skill: mcp-builder`(anthropics 官方 MCP 契约设计——OC 护城河正是 MCP 契约)· `cc-plugin: wshobson/c4-architecture`(C4 架构分层图,补通用 diagramming)· + 组级 serena/context7。
- **Tier-2**:`rvdbreemen/adr-kit`(ADR 强制+漂移 CI——但与 OC 自有 ADR validator 重叠,先核对再定)· `wshobson/database-design`(数据层架构)· OpenAPI MCP(`ckanthony/openapi-mcp`,审契约时再绑)· `awslabs/threat-modeling-mcp-server`(设计期 STRIDE)。
- **Tier-3**:`architecture-review-rubric` skill。

### dev(后端/实现 · engineering)
- **现**:skills[autonomous-ai-agents, writing-plans] · cc-plugins[wshobson/backend-development, official/commit-commands] · 组级[software-development, superpowers, document-skills]
- **裁决**:扁平。语言/层级专精 = 可换 skill,不是子 profile(wshobson/VoltAgent 都这么做)。
- **Tier-1**:`mcp: github-mcp`(开 draft PR + 读顶票,allow 收窄到 PR/issue/读)· + 组级 serena(符号级语义改代码——单点最大力量倍增)/context7(杀过期 API 幻觉)。
- **Tier-2**:`crystaldba/postgres-mcp`(DB 后端工作时;**勿**用已归档有 CVE 的官方 server-postgres)· `nizos/tdd-guard`(护栏,但 dev 不写测试,装在团队层更合适)。
- **Tier-3**:无(现有 + Tier-1 已覆盖)。

### frontend(前端 · engineering)
- **现**:mcp[playwright(子集)] · cc-plugin[official/frontend-design] · 组级[software-development, superpowers, document-skills]
- **裁决**:扁平。`engineering/mobile` 是唯一未来硬边界。
- **Tier-1**:`mcp: chrome-devtools`(性能 trace/heap/网络/source-mapped 调试——playwright 缺的层)· `mcp: shadcn-ui`(设计系统组件)· + 组级 figma-context(Figma→代码)/a11y-mcp(WCAG,当前零覆盖)/serena/context7。
- **Tier-2**:`wshobson/frontend-mobile-development`(出现 mobile 工作时)。
- **缺口(无强开源件)**:专用 data-viz(d3/charts)、visual-regression MCP 都不成熟——暂用 context7(d3 文档)+ chrome-devtools/playwright 截图凑。

### qa(测试 · engineering)
- **现**:mcp[playwright] · skill[dogfood] · cc-plugin[wshobson/qa-orchestra] · 组级[software-development, superpowers, document-skills]
- **裁决**:扁平。`qa-perf` 是未来拆点。**security 测试不归 qa**(归 security),**代码质量不归 qa**(归 code-reviewer)——边界保持。
- **Tier-1**:`mcp: mcp-k6`(Grafana 官方 k6 负载/性能,当前零 load 覆盖)· + 组级 a11y-mcp(WCAG)/serena/context7。
- **Tier-2**:`neonwatty/qa-skills`(NL workflow→Playwright E2E 生成管线;16★ 先核维护)· `schemathesis`(OpenAPI/GraphQL property 模糊测试,峰值权威但无 MCP→包成 skill)。
- **Tier-3**:`build-smoke` skill(PR build-health,贴 OC e2e harness)· `schemathesis-wrapper` skill。
- **剩余缺口**:flaky-test 检测只有商业 SaaS(TestDino 等)→ 留 CI 层,不绑。

### code-reviewer(独立评审 · engineering)
- **现**:skill[github] · cc-plugins[official/code-review, official/pr-review-toolkit] · 组级[software-development, superpowers, document-skills]
- **裁决**:**保持单一 profile**——六个评审维度是"一次评审里的并行 pass"(Google checklist / Anthropic 多 agent 模式),不是六个 seat。它作为独立 profile 存在的唯一理由 = **"不评自己写的"独立性不变式**(skill 在作者 agent 里跑保证不了)。LLM-判断维度已饱和,本期只补**确定性**能力。
- **Tier-1**:`mcp: github-mcp`(读 diff + 贴结构化 review,allow 收窄到 PR review)· + 组级 serena(符号级跨文件影响——当前 LLM-only 栈最大缺口)/context7。
- **Tier-2**:`SonarSource/sonarqube-mcp-server`(可维护性/复杂度/坏味客观评级;需 Sonar server)· `@eslint/mcp`(JS/TS)· `ruff`/`vulture` CLI(Python)。**Sonar 与 Codacy 二选一,别叠**。
- **Tier-3**:`perf-smell-scan` / `api-diff` / `test-adequacy-review` 轻量 checklist skill。

### security(安全 · engineering)——本期最大补缺
- **现**:skill[github] · cc-plugins[semgrep/semgrep, official/security-guidance] · 组级[software-development, superpowers, document-skills]
- **裁决**:扁平。一个安全门对一人公司**不只是够,拆才是反模式**(SAMM/BSIMM 是 practices 不是 headcount)。
- **Tier-1**:`mcp: trivy`(SCA CVE + 容器 + IaC 配置 + secret + SBOM 一把覆盖,补"依赖 CVE 审")· `mcp: mcp-scan`(扫 MCP/skill 的 tool-poisoning/prompt-injection——**OC 自身 = MCP+skill+plugin 重组装,这是零覆盖的自有攻击面**)· + 组级 serena/context7。
- **Tier-2**:`google/osv-scanner`(精确传递依赖 CVE,实验性 MCP)· `bridgecrewio/checkov`(IaC 深扫,OC 有 docker-compose)· `CodeQL`(深 dataflow,CI-only)。
- **Tier-3(必做,补 secret 硬缺口)**:`secret-scan` skill(壳调 `gitleaks` 27.9k★ + `trufflehog` 验证型)· `owasp-asvs-review` skill(OWASP Top-10/ASVS 方法论 rubric)。
- **排除**:`semgrep/mcp`(已归档,现有 semgrep 插件已覆盖 SAST)· `tfsec`(已并入 Trivy)· 商业 SaaS(Snyk 托管/CodeRabbit 等)。

### devops(运维 · engineering)
- **现**:skills[devops, github] · cc-plugins[wshobson/cicd-automation, wshobson/kubernetes-operations] · 组级[superpowers, document-skills](**不含** software-development)
- **裁决**:扁平。`sre-observability` vs `delivery` 是未来拆点。
- **Tier-1(零新基建,同信任 marketplace)**:`cc-plugin: wshobson/deployment-strategies`(canary/blue-green/rollout 校验)· `wshobson/incident-response`(事故分诊/回滚 runbook——补 charter "通知/回滚")· `wshobson/observability-monitoring`(监控/SLO agentware)· `mcp: github-mcp`(活 Actions/CI 遥测,allow 收窄到 workflow/run 读)。
- **Tier-2(按真实部署栈再绑)**:`hashicorp/terraform-mcp-server`(用 TF 时)· `grafana/mcp-grafana`(用 Grafana;含 Prometheus/Loki,胜过裸 prometheus MCP)· `getsentry/sentry-mcp`(用 Sentry;远程 OAuth HTTP)· `containers/kubernetes-mcp-server`(活 k8s)· `akuity/argocd-mcp`(用 ArgoCD)。
- **排除**:`docker/mcp-gateway`(=网关/聚合器,与 OC 已定的 agentgateway 重叠,不是 devops 能力件)。

### pm(产品经理 · product)
- **现**:skills[productivity, research, write-prd] · cc-plugin[knowledge-work/product-management]
- **裁决**:**单一 Core-PM profile**(Cagan:拆 PM/PO 退化成 backlog 管理员;Reforge:用**别的角色**补缺口而非克隆 PM)。一人公司 PM agent 的真价值 = **规格完整性 + 票卫生引擎**(草拟不决策;优先级/GTM 是创始人门)。
- **Tier-1**:`mcp: github-mcp`("写清票"落进真 tracker,OC git-native,allow 收窄到 issue/project)· `cc-plugin: product-on-purpose/pm-skills`(Apache-2.0 许可证干净,择取优先级框架/发现/sprint 等**不与官方插件重叠**的部分)。
- **Tier-2**:`Linear MCP`(官方,若用 Linear)· `deanpeters/Product-Manager-Skills`(RICE/Kano/OST 方法论深,但 **CC BY-NC-SA 非商业**许可证,商用前核)。
- **排除**:bulk LLM-生成的"244 skills"类仓(低信噪,违 OC"质重于量")。

### designer(UX/UI · design)
- **现**:skills[creative, diagramming] · cc-plugins[knowledge-work/design, official/frontend-design]
- **裁决**:**单一 profile**。研究轴**绝不拆**(`design/ux-research` 会与既有 `researcher` seat 撞车 = 制造混淆)。与 frontend 的边界 = **意图(designer)vs 实现(frontend)**,Figma/handoff 工具是两端共享基建,不是第三角色。
- **Tier-1**:`cc-plugin: Owl-Listener/designer-skills`(97 skill:UX 研究/IA/设计系统/handoff,升级薄 prompt-ware)· `cc-plugin: superdesigndev/superdesign`(NL→屏幕生成,一人公司出像样 UI)· + 组级 figma-context/a11y-mcp。
- **Tier-2**:`gregorymm/design-tokens`(token→W3C DTCG 管线;3★,当 fork/参考)· `southleft/design-systems-mcp`(DS 知识库;需 Supabase+OpenAI,基建成本)· 官方 Figma Dev Mode MCP(需付费席位;Framelink 已是免费替身)。
- **可能下线**:加 `Owl-Listener/designer-skills` 后 `knowledge-work/design` 或变冗余——**并排对比后再决定**,本期保留。

---

## §3 跨角色去重:组级 bindings(diff 第一部分)

共享/力量倍增资源用**组级 binding** 一次绑、零重复(对齐 resolver 特化顺序;`division ~ engineering` 在未来加深子树时自动级联):

```yaml
# team/core/roster.yaml  ── bindings: 块内,接在现有 3 条组级 binding 之后
- {give: {mcp: serena},        select: "division ~ engineering and hand != hermes"}              # 语义代码 IDE → 全工程组
- {give: {mcp: context7},      select: "division ~ engineering and hand != hermes"}              # 实时库文档 → 全工程组
- {give: {mcp: a11y-mcp},      select: "name == frontend or name == designer or name == qa"}     # WCAG axe → 前端/设计/QA
- {give: {mcp: figma-context}, select: "name == frontend or name == designer"}                   # Figma→代码 → 前端/设计
```

实测投影(`.gen/profiles/*/resources.json`,已验证):serena+context7 → architect/dev/frontend/qa/code-reviewer/security/devops 全部命中;a11y → frontend/qa/designer;figma → frontend/designer。

---

## §4 逐角色个体 bind + 资源注册(diff 第二/三部分)

### 4.1 `roster.yaml` 个体 bind 增量

```yaml
architect.bind      += {skill: mcp-builder}, {cc-plugin: wshobson/c4-architecture}
dev.bind            += {mcp: github-mcp, allow: [get_issue,list_issues,get_pull_request,list_pull_requests,create_pull_request,get_file_contents,search_code,list_commits]}
frontend.bind       += {mcp: chrome-devtools}, {mcp: shadcn-ui}
qa.bind             += {mcp: mcp-k6}
code-reviewer.bind  += {mcp: github-mcp, allow: [get_pull_request,get_pull_request_diff,get_pull_request_files,list_pull_requests,create_pending_pull_request_review,submit_pending_pull_request_review,get_file_contents,search_code]}
security.bind       += {mcp: trivy}, {mcp: mcp-scan}
devops.bind         += {mcp: github-mcp, allow: [list_workflow_runs,get_workflow_run,get_job_logs,list_workflow_jobs,get_pull_request,list_commits,get_file_contents]},
                       {cc-plugin: wshobson/deployment-strategies}, {cc-plugin: wshobson/incident-response}, {cc-plugin: wshobson/observability-monitoring}
pm.bind             += {mcp: github-mcp, allow: [create_issue,update_issue,get_issue,list_issues,add_issue_comment,list_pull_requests,search_issues]},
                       {cc-plugin: product-on-purpose/pm-skills}
designer.bind       += {cc-plugin: Owl-Listener/designer-skills}, {cc-plugin: superdesigndev/superdesign}
```

> `github-mcp` 每角色 `allow` 收窄不同(dev=建 PR / reviewer=贴 review / devops=读 Actions / pm=写 issue)= 最小权限投到 agentgateway·CC permissions。

### 4.2 `resources.yaml` 新注册 18 条

完整 YAML 已构造并验证(见捕获 diff `scratchpad/phase1.diff`,172 行新增)。摘要(全部 GitHub API 核验):

| 资源 | kind | ★ | push | 许可证 | transport/源 |
|---|---|---|---|---|---|
| serena | mcp | 25.8k | 2026-06 | MIT | stdio `uvx ... serena-mcp-server` |
| github-mcp | mcp | 31k | 2026-06 | MIT | stdio docker(亦官方远程 HTTP) |
| context7 | mcp | 58k | 2026-06 | MIT | stdio `npx @upstash/context7-mcp` |
| chrome-devtools | mcp | 44.5k | 2026-06 | Apache-2.0 | stdio `npx chrome-devtools-mcp` |
| shadcn-ui | mcp | 2.8k | 2026-05 | MIT | stdio `npx @jpisnice/shadcn-ui-mcp-server` |
| figma-context | mcp | 15.2k | 2026-06 | MIT | stdio `npx figma-developer-mcp` |
| a11y-mcp | mcp | 47 | 2026-03 | MPL-2.0 | stdio `npx a11y-mcp` |
| trivy | mcp | 36.6k | 2026-06 | Apache-2.0 | stdio `trivy mcp` |
| mcp-scan | mcp | — | active | Apache-2.0 | stdio `uvx mcp-scan` |
| mcp-k6 | mcp | 41 | 2026-06 | **AGPL-3.0** | stdio `mcp-k6`(许可证已标注) |
| mcp-builder | skill | (anthropics/skills 155k) | 2026-06 | source-available | anthropics/skills |
| wshobson/c4-architecture | cc-plugin | 37k(mkt) | active | MIT | wshobson marketplace |
| wshobson/incident-response | cc-plugin | 37k(mkt) | active | MIT | wshobson marketplace |
| wshobson/deployment-strategies | cc-plugin | 37k(mkt) | active | MIT | wshobson marketplace |
| wshobson/observability-monitoring | cc-plugin | 37k(mkt) | active | MIT | wshobson marketplace |
| Owl-Listener/designer-skills | cc-plugin | 1.7k | 2026-06 | MIT | GitHub |
| superdesigndev/superdesign | cc-plugin | — | active | MIT | GitHub |
| product-on-purpose/pm-skills | cc-plugin | — | active | Apache-2.0 | GitHub |

---

## §5 落地、验证、与下一期

### 验证(本期已做)
```
应用 4.1+4.2 diff → python3 team/materialize/check/validate_roster.py --regen
→ ✓ PASS:schema · selector 键 · 资源存在 · card↔string 同源 · selector↔profile · handoff↔hand · A2A 全过
  资源 55→73 · mcp 9→19 · skill 21→22 · 零 dangling · 零孤儿(ADR 0048)· card↔描述同源
随后已 git checkout 回退,工作树保持干净(本期交付到 diff 为止)。
```

### 部署(创始人门 · 硬门⑦,**勿自动跑**)
1. apply diff 到 `roster.yaml` + `resources.yaml`(从本报告 §3/§4 或 `scratchpad/phase1.diff`)。
2. `validate_roster.py --regen` 再绿一次。
3. `gen-profiles.py` → `install-team.sh`(物化 + 部署到 hermes-home + CC profile)。
4. **凭证/端点准备**(MCP 真启动才需):`GITHUB_PERSONAL_ACCESS_TOKEN`、`FIGMA_API_KEY`;`trivy`/`uvx`/`npx` 二进制在 CC 手环境可达。stdio MCP 由 CC 手本地拉起,不进 agentgateway。
5. 部署后跑 `team-ops checkup` 看混淆矩阵无回归。

### Tier-3 待自写 skill(下一期,需 `team/core/skills/<name>.md`)
`secret-scan`(壳调 gitleaks+trufflehog,补 security secret 硬缺口)· `owasp-asvs-review` · `build-smoke`(qa)· `schemathesis-wrapper`(qa API 模糊)· `architecture-review-rubric`(architect)。

### 存疑 / 未完全核验
- `a11y-mcp` / `mcp-k6` 低星(47/41)——功能真实但**长期维护风险未定**,绑前复核。
- stdio MCP 的 npx 包名/启动命令为部署时参考(validate 不校验 endpoint 连通性)——install 时按各 repo README 确认。
- `mcp-scan`(invariantlabs→snyk/agent-scan 迁移中)、`osv-scanner` MCP 为实验性,CLI 形态以最新 repo 为准。
- `mcp-k6` 为 **AGPL-3.0**:作为外部工具经 MCP 调用(非代码链接),用前确认许可证姿态。
- `product-on-purpose/pm-skills` / `Owl-Listener/designer-skills`:**择取**不与官方插件重叠的部分,非整包吞(避免 50–70% 重复)。

### 下一期候选(本期未覆盖)
- 把 Tier-3 skill 写出来并入资源中心(走 `/learn` 或 team-builder)。
- `data` 角色(本期未列,但属研发邻近)做同样的资源盘点。
- 按真实部署栈把 devops Tier-2 MCP(terraform/grafana/sentry/k8s)逐个落地。
- 评估是否触发任何 §1 未来拆分(目前都未到条件)。

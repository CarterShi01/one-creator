> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../design/`](../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 oh-my-hermes / monge-ai 落地配方,与「设计已完成」现状错位;其硬规则已实现。

# 基于 Hermes 打造 monge-ai 天团 — 落地 Playbook(怎么用)

> 配套 findings:[`hermes-team-research.md`](hermes-team-research.md)(为什么这么选 + 全部源)。本文 = **怎么用**:照搬哪个、怎么装、怎么改成 monge-ai、编排怎么配。
> 事实来源:深爬 5 个 repo 的真实文件(raw.githubusercontent.com,均 `main` 分支)。

---

## 0. 各项目分工(用哪个干什么)

| 项目 | 角色 | 怎么用 |
|---|---|---|
| **`Salomondiei08/oh-my-hermes`** | **研发底盘 + 编排范本**(照搬主体) | clone → `install.sh` 拷文件 → `setup-cto.sh` 建 6 profile + kanban + cron |
| **`jnMetaCode/agency-agents-zh`** | **业务/领域角色库**(补 marketing/finance/翻译) | `convert.sh --tool hermes` → `install.sh --tool hermes --category X`,装成 **skill** |
| **`love19870821/agentcompany-os`** | **风险门工作流 SPEC** | 借它 `launch-project`(部门链 + risk 标签 + 末端人工审批门)的设计,不抄薄角色 |
| `outsourc-e/hermes-workspace`(Swarm)+ `1ilkhamov/opencode-...` | **编排硬规则范本** | 港"per-role preset / 强制评审门 / dispatcher-only / proof checkpoint"模式 |

---

## 1. 第一步:照搬 oh-my-hermes(研发底盘)

**结构**:`agents/`(6 角色 .md)+ `skills/`(23 个标准 SKILL.md)+ `workflows/`(5 个)+ `scripts/`。纯文件 glue,无 runtime——契合 glue-only。

**装(两个 installer,分清):**
```bash
git clone https://github.com/Salomondiei08/oh-my-hermes ~/oc/external/oh-my-hermes
cd ~/oc/external/oh-my-hermes
bash install.sh        # 仅把 skills/workflows/agents 拷进 ~/.hermes/(无 profile/无 model)
```
`scripts/setup-cto.sh` 才是真正接线(幂等):① 检查 hermes;② **`hermes profile create` 每个角色**(cto/pm/dev/qa/ops/security);③ 把 `agents/<role>.md` 拷成 `profiles/<role>/agent-role.md`(**注意:是 agent-role.md,不是 SOUL.md**);④ `hermes kanban init`;⑤ GitHub token(`gh auth login`);⑥ 存 memory;⑦ **4 个 cron**(15min 健康检查 / 整点 triage / 每日 9 点 CTO 日报 / 每周一安全评估)。**不设 model**(model 走各 profile 默认 → 对你的封号教训安全,别加 shim)。

**6 个角色(脑/手分工已替你定好):**
| 角色 | 定位 | 不做 |
|---|---|---|
| **CTO** `hermes-cto` | **脑/总指挥**:只委派/监控/决策,`kanban watch`;对创始人只说人话 | 不写代码 |
| PM `hermes-pm` | 拥有 backlog,写清票(Title/Why/Acceptance/Priority) | 不实现/不 merge |
| Dev `hermes-dev` | 挑顶票→**choose-engine**(ops→Hermes terminal;1-2文件→Codex;3+/新特性→Claude Code)→开 draft PR | 不 merge/不部署/一次只一票 |
| QA `hermes-qa` | 审 PR→跑 build/typecheck/预览健康→**人话总结给创始人** | 不 merge/不改代码 |
| Ops `hermes-ops` | Vercel 部署 + 三层健康检查 + 15min cron + 通知 + 回滚 | 不写业务代码 |
| Security `hermes-security` | secret 扫描 + npm/pip audit + OWASP + RLS;**Critical 直接 block** | 不写修复 |

**怎么跑(cto-loop.md):** 整点 cron → PM `auto-issue-triage`(打分挑顶票建卡)→ CTO 分派 → Dev 实现+PR → **Security 审 → QA 审 → CTO `await-merge-approval`(发 YES/NO/LATER 给你,等你 YES 才 merge)** → Ops post-deploy 健康检查。**Kanban 是唯一真相源;merge 永远人工。**

**前提**:Hermes v0.13+、单实例单 gateway、`gh` 已认证 + GitHub 细粒度 token;**默认栈写死 Next.js + Supabase + Vercel**(下一步要换)。

---

## 2. 第二步:改造成 monge-ai(改哪些文件)

### (a) 加领域手 `mongolist`(最高价值)
1. **建 `agents/mongolist.md`**(拷 `agents/security.md` 的"向 CTO 汇报的专家评审"结构):身份=传统蒙文(Hudum/Todo/Cyrillic)编码/整形专家;职责=校验 Unicode 规范化、FVS/MVS、转写往返、垂直渲染;**对编码回归 block merge**;不写修复。
2. **`scripts/setup-cto.sh`** 的两个循环都加 `mongolist`(§2 profile create + §3 拷 agent-role.md)。
3. **`workflows/cto-loop.md`** 在 Dev→Security 之间插 mongolist 编码评审门 + 角色表加一行。
4. **`scripts/verify.sh` / `uninstall.sh`** 的角色/skill 数组加 `mongolist`(否则检查/卸载漏)。
5. (可选)`skills/encoding-review.md`(拷 `security-review.md`)跑你的编码黄金测试集(mongol_code 往返 + HuffmanTranslit 无损断言 + r12a 校验)。

### (b) 换掉 Next.js 起步栈(monge-ai 多半是 Python)
- **`scripts/bootstrap.sh`**:把写死的 Next.js `AGENTS.md`/`.env.example`/`src/app/api/health/route.ts` 换成 Python(FastAPI `GET /health`)+ `pip/pytest/ruff` 构建命令。
- **`templates/AGENTS.md.template` + `templates/healthcheck/`**:换成 Python 栈(`express-health.js` 已给非 Next 范式)。
- `examples/starter-app/` 删或换成 monge-ai 最小起步。

### (c) 换部署平台(若不用 Vercel/Supabase)
- 重写 `agents/ops.md` + `skills/deploy-to-vercel.md` + `skills/connect-supabase.md` 指向你的平台(HF Spaces/Modal/Fly/GPU 机),改健康检查 cron URL。

### (d) model(别踩封号坑)
- repo 里**没有 model 配置**——model 走各 Hermes profile 默认。要分档就 `setup-cto.sh` §2 建完 profile 后加 `hermes` 设 model 命令,或建完手动设。**绝不加 OAuth/API-key shim**(见记忆 oauth-haiku-shim-caused-account-ban)。

### (e) 指向 monge-ai(纯运行时,无需改文件)
```bash
cd /path/to/monge-ai && bash ~/oc/external/oh-my-hermes/scripts/bootstrap.sh   # 改好后
export GITHUB_TOKEN=... GITHUB_USERNAME=... GITHUB_REPO=<owner>/monge-ai
bash ~/oc/external/oh-my-hermes/scripts/setup-cto.sh
# Hermes 内:/goal 管理 monge-ai 仓,triage→实现→mongolist 编码审→security→qa→等我 YES 再 merge
```

---

## 3. 第三步:补业务/领域角色(agency-agents-zh)

```bash
git clone https://github.com/jnMetaCode/agency-agents-zh && cd agency-agents-zh
./scripts/convert.sh --tool hermes                                   # → integrations/hermes/<cat>/<slug>/SKILL.md
./scripts/install.sh --tool hermes --category marketing --category finance   # 分批装(避开 Discord 8000 字符上限)
```
- **装成 skill(全局层,一个脑共用),不是 profile** —— 正合 CLAUDE.md"角色是可复用能力、别每角色开 profile"。
- 角色 .md 自带 SOUL 式结构(身份/使命/规则/交付物模板/工作流/指标),slug=文件名(ASCII 安全)。
- **给 monge-ai 挑这些**:
  - 财务:`finance-financial-forecaster`(runway/融资/SaaS 仪表盘)
  - 中国市场(若面向 CN/内蒙):`marketing-xiaohongshu-operator` / `douyin-strategist` / `wechat-official-account` / `bilibili-strategist`
  - 出海(若面向蒙古/全球):`marketing-tiktok-strategist` / `app-store-optimizer` / `seo-specialist` / `cross-border-ecommerce`
  - 产品/统筹:`product-manager` / `specialized-chief-of-staff`
  - **领域对口**:`specialized/language-translator`、`technical-translator-agent`、`specialized-cultural-intelligence-strategist`、`academic/academic-historian`、`academic-anthropologist`(传统蒙文文化/语言背景,真有用)
  - 质量门:`testing-reality-checker`(GO/NO-GO)
- ⚠️ **skill 不共享记忆** → 顺序协作时把上一个角色的输出粘进下一个提示。

---

## 4. 编排硬规则(从 Swarm + opencode 港过来,加固上面的 loop)

1. **per-role preset = 默认 skills + model 档 + 审批边界**。把 Swarm 的 `swarm.yaml` 块形状港进 Hermes profile:每角色定义 `skills`、`model`、`preferredTaskTypes`(路由键)、`greenlightRequiredFor`(merge/push/destructive/external-send/credential-change)。
2. **强制、分档的评审门(硬规则非建议)**:`reviewer ALWAYS → tester ALWAYS`;优先级 **security > quality > impl**;**security FAIL → 立即停**;**3 次迭代上限 → 升级给人**。**最强 model 给门角色(reviewer/security/tester),便宜 model 给侦查(finder/planner)**。
3. **dispatcher-only 总指挥**:orchestrator **无 write/exec 工具**("You are NOT an executor"),worker 回**带证据的 checkpoint**(`STATUS/RESULT/CREATED/SUMMARY/ISSUES` 块);不可逆/对外动作进 **greenlight Inbox** 等人批。
4. **常驻 mission → Hermes cron/RemoteTrigger**:ops-watch / inbox-triage 这类后台角色用 cron 跑(oh-my-hermes 已有 4 个 cron 范例)。

---

## 5. 业务上线风险门(借 agentcompany-os 的 SPEC)

把它 `launch-project` 的 risk-tagged 链当工作流规范:部门链每步标 `risk: low/medium/high`,**只在 `high` 的对外发布步设 `requires_human_approval: true`**。落到 monge-ai = 任何"对外/花钱/删数据/发布"步骤必须人工 YES——和你 CLAUDE.md 的 HITL 红线一致。它的 Hermes adapter 只产 ROLE_PROMPTS.md/WORKFLOW_PROMPTS.md 拷进项目 workspace(不建 profile/skill),所以**只借工作流 SPEC,不用它当底盘**。

---

## 6. 脑/手配重(回扣"头轻手重",落到这套)

- **脑/持久 profile(少而精,4–6 个)**:CTO(总指挥)+ PM + Dev + QA + Ops + Security + **mongolist**——这些上 Kanban、带记忆、你协调它们。
- **手内部广度专家库(按需,不 profile 化)**:Dev 这只手按 choose-engine 召唤 Claude Code/Codex;业务/领域 skill(agency-agents-zh 那批)是**全局 skill**,谁需要谁调。
- **一条指挥链 = Hermes Kanban**;别再开第二个 orchestrator(用 oh-my-hermes 的 CTO loop 就够,别叠 agency-orchestrator/agent-organizer)。
- **真痛点是所有权/状态**:oh-my-hermes 已用 Kanban 卡 + memory 解决("current-task"/"pending-approval");heartbeat + v0.13 僵尸检测自动重试。

---

## 7. 落地顺序 checklist
1. `df -h /` 确认有空间;`install.sh` 拷 oh-my-hermes 文件。
2. 加 `agents/mongolist.md` + 改 setup-cto/verify/uninstall 的角色数组。
3. Python 化 `bootstrap.sh` + `templates/`;换部署平台改 ops.md/deploy skills。
4. `setup-cto.sh`(建 7 profile + kanban + cron);**别加 model shim**。
5. `agency-agents-zh`:`convert` + `install --category finance/marketing/...` 装精选业务/领域 skill(分批避 8000 限制)。
6. 在 cto-loop 插 mongolist 编码门;评审门按 §4 加固(强制 reviewer/security/tester + 3 次上限)。
7. `/goal` 指向 monge-ai 跑一轮,merge/发布永远等你 YES。

## 注意事项
- oh-my-hermes:`install.sh` 在**仓根**不是 scripts/;只有 `main` 分支;角色文件是 `agent-role.md` 非 `SOUL.md`(要标准 distribution 自己重命名+加 `distribution.yaml`)。
- agency-agents-zh:Discord 模式 slash 命令 8000 字符上限,**务必 `--category` 分批**;skill 不共享记忆。
- 大任务前先查盘(见记忆 check-disk-before-fanout-tasks)。

---

## 附:深爬源(均 main 分支 raw)
- oh-my-hermes:`/agents/*.md` `/skills/*.md` `/workflows/*.md` `/install.sh` `/scripts/{setup-cto,bootstrap,verify,uninstall}.sh`
- agency-agents-zh:`/scripts/{convert,install}.sh` `/marketing/*` `/finance/*` `/examples/workflow-*.md`
- agentcompany-os:`/packs/starter/company.yaml` `/src/agentcompany/adapters/hermes.py`
- hermes-workspace:`/docs/swarm/ROLES.md` `/swarm.yaml` `/agents/*/README.md`
- opencode-hermes-multiagent:`/opencode.json` `/agent/core/hermes.md` `/agent/subagents/**`

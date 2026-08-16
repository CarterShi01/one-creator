> ⚠️ **历史调研档（去锚定、无权威）。** 旧 Team projector 时代的一次性部署清单；系统现状以 `docs/design/` 为准。

# resource-model deploy runbook — tier/usage/eval 的 live 接线(ADR 0051/0052)

> **已退役（2026-08-16）**：本文记录旧 Team projector / `install-team` 迁移基线，只用于追溯，
> 不得照此部署。现行 Agent 接口由 Agent Profile 与 Brain release 编译，并由 Distribution
> `resolve → plan → render → package → apply` 交付；参见
> [`agent-interface-release-lifecycle.md`](../design/agent-interface-release-lifecycle.md) 与
> [`distribution/README.md`](../../distribution/README.md)。

> **范围**:把 `work/resource-model` 分支里**沙箱不可验、碰 live brain-mcp / agentgateway / 真实 ~/.claude** 的接线,在**部署机**照此接通。沙箱侧(schema/validator/skill/rubric/台账/货架算法)已全绿合入,API 就绪。
> **前提**:本分支已 merge + `install-team` 跑过(team-builder 已带 `learn-from-*`/`skill-eval-gate`)。
> **顺序**:0(前提)→ E10(评估门,最轻)→ E11(用量采集·三层收敛 ADR 0053)→ E7(tier-0 货架)。每项独立、可分批、可回滚。
> **铁律**:① 凡写真实 `~/.claude`/`$CODEX_HOME` 前先 `cp -r` 备份;② usage 写方 fail-safe,绝不阻塞主流程;③ 评估门**绝不自动 promote**。

---

## 0. 前提:创始人给真实资源标 tier(一次性,非代码)

E7 货架在没有 `tier:0` 资源时是空的。先在 `team/core/resources.yaml` 给**真·共享基础件**标 `labels.tier: 0`(Debian-Priority 判断,你拍):
- 候选(举例,你定):`brain`/`team`/`work` 上手 skill、`lark-mcp`、`github` skill —— 凡"裸用任一手都该默认有"的。
- 标完 `python3 team/materialize/check/validate_roster.py --regen`(tier:0 自动豁免孤儿),再 `gen-profiles` → `.gen/hands/<hand>/global-resources.json` 就有内容了。
- **不确定就先不标**:tier 是声明,宁缺毋滥(空货架无害)。

---

## E10. 入册前评估门接进 promote(扩 0046)

**机制**:`skill-eval-gate` 是 prompt-ware skill,由 **team-builder agent 在跑 `promote-learned.py` 之前**在会话内执行(LLM 打分);`promote-learned.py` 这个脚本被人工调用本身 = 0046 的 HITL 门。两件事:

**(a) agent 侧(as-code,已就绪 → 只需 install-team)**
- team-builder 已绑 `skill-eval-gate`(本分支)。`install-team` 后它就在 team-builder profile 里。
- 确认 team-builder 的 SOUL/charter 含一句"promote 候选 skill 前必跑 `skill-eval-gate`,block 则不 promote"。若无 → 在 `team/core/roles/team-builder.md` 加一行(as-code,过 PR),再 install-team。

**(b) 代码侧确定性安全底线(可选硬化,推荐)**
即便 agent 漏跑 LLM 评估,也给 `promote-learned.py` 加一道**确定性安全预检**(secret/破坏性命令),硬 block:
- **WHERE**:`brain-mcp/bridge/sourcing/promote-learned.py` `main()`,**在读完 `content`(行 ~90)之后、调 `learn-skill.py`(行 ~103)之前**插:
  ```python
  # E10 确定性安全底线(ADR 0052;LLM 5 维评估在 agent 侧,这里只兜安全一票否决)
  import re
  _DANGER = [r'-----BEGIN [A-Z ]*PRIVATE KEY', r'AKIA[0-9A-Z]{16}', r'sk-[A-Za-z0-9-]{20,}',
             r'rm\s+-rf\s+/', r'curl[^\n]*\|\s*(sh|bash)']   # sk- 含连字符(覆盖 sk-ant-/sk-proj-);去掉 eval( (markdown 里太常见,误伤)
  _hit = [p for p in _DANGER if re.search(p, content)]
  if _hit and not a.force:
      print(json.dumps({"error": f"eval-gate 安全底线 block:命中 {_hit};人工核 + --force 方可越过",
                        "verdict": "block"}, ensure_ascii=False)); sys.exit(2)
  ```
- **VERIFY**:造一个含 `sk-xxxx...` 的候选 skill → `promote-learned.py --role X --skill Y` 应 exit 2 + verdict:block;干净候选照常 promote。
- **ROLLBACK**:删这段(纯增量,无副作用)。

> 注:完整 5 维 LLM 评估(功能/契合/触发/可靠)留 agent 侧(`skill-eval-gate.md` rubric);脚本只兜**安全**这一确定性维度。

---

## E11. 用量采集(三层收敛 + OTel adapter,ADR 0053)

> ⚠️ **重设计(ADR 0053)**:取代原"CC PostToolUse hook + agentgateway 日志折叠"(CC-专属 + 重造 CC 原生 OTel)。
> 平台中立 = **能收敛的收敛 + 少数联邦点用 adapter 映成中立 event**(`oc_usage.record`,对齐 OTel `gen_ai.tool.name`)。三层各自接:

### ① MCP·leaf 服务 → agentgateway(收敛,已在发)
- **机制**:agentgateway `:15020` 已 live 发 `agentgateway_mcp_requests_total{method, server, resource, ...}`(Prometheus)。周期 job 抓 `method=tools/call` 行 → `oc_usage.record(name=<server/resource>, kind=mcp, hand=<route>)`。**只取 metric(不 parse 日志)**。
- **暴露**:gateway `:15020` 现在 `127.0.0.1`;同网络容器可抓(`docker exec oc-hermes-agent curl http://oc-agentgateway:15020/metrics`),或加个 sidecar/cron scraper。
- **特例(不数)**:通用型 mcp(serena/github/notion…)+ 系统 mcp(team-ops/workflow-ops)= 直连/stdio、tier-0/系统、**本就不排 usage**(与 tier 咬合)——不接。
- **VERIFY**:经 lark/playwright 调几次 → scraper 跑 → `oc_usage.py counts` 见该 mcp。**ROLLBACK**:停 scraper。

### ② profile/role → brain-mcp/board(已 live,不新增)
- `checkup --usage` 已读 board 派工数(单写者 ADR 0009/0010)。无需接线。

### ③ in-hand skill → 各手薄 adapter(不可收敛,按平台)
| 平台 | 来源 | 接法 | 优先级 |
|---|---|---|---|
| **CC** | 原生 OTel(`tool_decision`/`tool_result` 带 skill+tool 名) | 开 `CLAUDE_CODE_ENABLE_TELEMETRY=1` + `OTEL_LOG_TOOL_DETAILS=1` → OTLP 收进一个轻 collector → fold `execute_tool`/skill 事件 → `oc_usage.record` | **先做**(原生最稳,非重造 hook) |
| **Hermes 原生** | 脑内进程(hand:none 角色在 brain 里跑) | brain 侧直接观测 skill 用量(原生 skill_manage/logs)→ record;**不经 brain-mcp**(它是脑本身) | 次(脑内顺手) |
| **Codex** | OTel-logs(`exec` 有 logs 无 metrics,issue #12913) | 从 Codex OTLP logs 的 tool-result 事件派生 → record;或先留缺口(`planned` 状态) | 后 |
- **VERIFY**:CC 开 OTel 后用 skill → collector fold → `counts` 见该 skill。**ROLLBACK**:关 OTLP export / 停 collector。

**CC adapter 具体件(已实现)**:`team/governance/usage/otel_ingest.py` —— 轻 OTLP/HTTP-JSON 接收器,fold CC 的 `claude_code.skill_activated`(属性 `skill.name`)+ `tool_result{tool_name=Skill}` → `oc_usage.record(kind=skill, hand=claude-code)`。**不数 MCP**(层①网关,免双计)。
- **起接收器**(daemon,靠近 CC 手的网络位):`python3 team/governance/usage/otel_ingest.py --port 4318`(或塞进 hermes-agent 容器 / 一个 sidecar)。
- **CC 侧开关**(OC 的 CC 手 env — 容器 `hermes-agent` 或 spawn CC 的 invoke 模板):
  ```bash
  CLAUDE_CODE_ENABLE_TELEMETRY=1  OTEL_LOGS_EXPORTER=otlp  OTEL_LOG_TOOL_DETAILS=1
  OTEL_EXPORTER_OTLP_PROTOCOL=http/json
  OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=http://<otel_ingest-host>:4318/v1/logs
  ```
- **Hermes/Codex** 同 adapter 模式:Hermes 脑内直接 record(不发网络)、Codex 发 OTLP-logs 到同一接收器(exec 无 metrics,靠 logs 事件)——接收器已平台无关(任何手发 `skill_activated`/tool_result 都 fold)。

> **加新平台 = 加一个 skill-adapter(表里加一行)**;`oc_usage`/`resource_pk`/台账 schema 零改。leaf-mcp 真流量收敛到 gateway 的进度依赖 ADR 0044/0047 统一部署——未满前该部分由各手 OTel(它同时发 mcp+skill 工具事件)兜底。

---

## E7. install-team 把 tier-0 货架装到手全局 dir

**机制**:`install-team.sh` 读 `.gen/hands/<hand>/global-resources.json`,把 tier-0 资源装到**该手裸用时的默认 config dir**(非 per-role)。

- **WHERE**:`team/materialize/install/install-team.sh`,**per-role 循环之后**加一段 per-hand 货架安装:
  ```bash
  # E7 tier-0 共享货架(ADR 0051):装到手裸用的全局 config dir(非 per-role profile)
  for hand in claude-code codex; do
    shelf="$TEAM_DIR/.gen/hands/$hand/global-resources.json"
    [ -f "$shelf" ] || continue
    case "$hand" in
      claude-code) GDIR="${OC_CC_GLOBAL:-$HOME/.claude}";   SK="$GDIR/skills" ;;
      codex)       GDIR="${OC_CODEX_HOME:-$HOME/.codex}";   SK="$GDIR/skills" ;;
    esac
    # ⚠️ 写真实 ~/.claude/~/.codex 前先备份:cp -r "$GDIR" "$GDIR.bak.$(date +%s)"
    python3 - "$shelf" "$TEAM_DIR/core/skills" "$SK" <<'PY'
import json,os,sys,shutil
shelf,src,dst=sys.argv[1],sys.argv[2],sys.argv[3]
sk=(json.load(open(shelf)) or {}).get("skills",[])
os.makedirs(dst,exist_ok=True)
for n in sk:
    s=os.path.join(src,f"{n}.md")
    if os.path.isfile(s): shutil.copy2(s,os.path.join(dst,f"{n}.md")); print("  ✓ 货架装",n)
PY
    # mcp 货架:json 里的 mcp 名 → 全局 .mcp.json / `claude mcp add`(按 hand 实测接;此处略,见下)
  done
  ```
- **Hermes**:无干净"全局"(本就 per-profile)→ **暂不为 hermes 装货架**(它无 profile-less 裸用场景);若将来要,落某共享 base profile,决策那时定。
- **mcp 货架**:tier-0 的 mcp(如 lark-mcp)→ 写手全局 mcp 配置(CC: `~/.claude/.mcp.json` 或 `claude mcp add -s user`;Codex: `$CODEX_HOME/config.toml`)。按部署机实测接,端点取自 `resources.yaml`。
- **VERIFY**:标一个 tier:0 skill → `gen-profiles` → `install-team` → 裸开一个**无角色** CC 会话(默认 `~/.claude`)→ `/` 看得到该 skill;per-role profile 不受影响(它走 bind)。
- **ROLLBACK**:`rm $GDIR/skills/<货架skill>.md`(或恢复 `$GDIR.bak.*`);货架是 copy-in,删干净即回退。

---

## 端到端冒烟(全接完后)
1. 标 1 个 tier:0 skill + 1 个 tier:0 mcp → gen-profiles → install-team → 裸用手见货架(E7)。
2. 用几个 skill + 调几次 leaf mcp → `checkup --usage` 资源段有计数(E11)。
3. `resource_pk "<需求>" --kind skill` → 排序受 usage 影响(实测>先验)。
4. 造一个含 secret 的候选 → `promote-learned.py` 被安全底线 block(E10);干净候选过 eval-gate + 人工 YES 才进资源中心。

> 全部 live 项做完后,回填本文件各项 ✅,并把 `resource-model-execution-plan.md` 的 E7/E10/E11 deploy 行标完成。

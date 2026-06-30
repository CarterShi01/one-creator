# resource-model deploy runbook — tier/usage/eval 的 live 接线(ADR 0050/0051)

> **范围**:把 `work/resource-model` 分支里**沙箱不可验、碰 live brain-mcp / agentgateway / 真实 ~/.claude** 的接线,在**部署机**照此接通。沙箱侧(schema/validator/skill/rubric/台账/货架算法)已全绿合入,API 就绪。
> **前提**:本分支已 merge + `install-team` 跑过(team-builder 已带 `learn-from-*`/`skill-eval-gate`)。
> **顺序**:0(前提)→ E10(评估门,最轻)→ E11a(skill 用量)→ E7(tier-0 货架)→ E11b(mcp 用量)。每项独立、可分批、可回滚。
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
  # E10 确定性安全底线(ADR 0051;LLM 5 维评估在 agent 侧,这里只兜安全一票否决)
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

## E11a. CC hook → skill 用量 spool

**机制**:CC `PostToolUse`(Skill 工具)hook 把 skill 激活事件 spool 进 `oc_usage`(metadata-only)。模仿 `reflux-deposit.sh` 的 oc-gate 限闸。

- **新建** `team/materialize/render/cc/hooks/usage-spool.sh`(as-code;install 时投到手全局 hooks):
  ```bash
  #!/usr/bin/env bash
  # PostToolUse hook(matcher: Skill)— skill 激活 → oc_usage.record(metadata-only)。fail-safe。
  set -euo pipefail
  _OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
  command -v python3 >/dev/null 2>&1 || exit 0
  [ -f "$_OC_GATE" ] && { OC_GATE_ANY_PROJECT=1 python3 "$_OC_GATE" || exit 0; }
  _IN="$(cat)"   # hook stdin JSON
  _NAME="$(printf '%s' "$_IN" | python3 -c 'import sys,json; d=json.load(sys.stdin); print((d.get("tool_input") or {}).get("skill") or (d.get("tool_input") or {}).get("name") or "")' 2>/dev/null || true)"
  [ -n "$_NAME" ] || exit 0
  python3 "<REPO>/team/materialize/resolve/oc_usage.py" record --name "$_NAME" --kind skill --hand claude-code >/dev/null 2>&1 || true
  exit 0
  ```
  (`<REPO>` 换成部署机 repo 路径,或经 env 注入;hook 路径键名按实测 CC 版本核 `tool_input` 字段。)
- **注册**:在 CC `settings.json`(手全局 `~/.claude/settings.json`)的 `hooks.PostToolUse` 加 `{matcher: "Skill", hooks:[{type:"command", command:"<path>/usage-spool.sh"}]}`。经 `update-config` skill 或手改。
- **VERIFY**:在一个 OC 项目里用一个 skill → `python3 team/materialize/resolve/oc_usage.py counts` 应见该 skill +1;`checkup --usage` 资源段显示它。
- **ROLLBACK**:从 settings.json 删该 hook 条目(台账文件可留)。

---

## E7. install-team 把 tier-0 货架装到手全局 dir

**机制**:`install-team.sh` 读 `.gen/hands/<hand>/global-resources.json`,把 tier-0 资源装到**该手裸用时的默认 config dir**(非 per-role)。

- **WHERE**:`team/materialize/install/install-team.sh`,**per-role 循环之后**加一段 per-hand 货架安装:
  ```bash
  # E7 tier-0 共享货架(ADR 0050):装到手裸用的全局 config dir(非 per-role profile)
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

## E11b. agentgateway → leaf-mcp 用量

**机制**:leaf MCP 资源(lark-mcp/a-browser…)经 **agentgateway** 代理(ADR 0047),不经 brain-mcp。MCP 用量 = 折 agentgateway 访问日志 → `oc_usage`。

- **WHERE**:`external/gateway/agentgateway/` —— agentgateway 有访问日志 / OTEL。两条路:
  - **轻**:周期 job(cron)读 agentgateway access log,按 route(= leaf mcp server 名)聚合 → `oc_usage.py record --name <mcp> --kind mcp`(metadata-only,只取 server 名 + 次数,不取参数/内容)。
  - **重**:agentgateway 插件/钩子在 route 命中时直接 record(若其插件机制支持)。
- **⚠️ 需部署机核**:agentgateway 的日志格式 / 是否暴露 per-route 计数 —— 这是 live infra,**先在部署机确认日志能拿到 route 名 + 次数**,再写折叠 job。
- **VERIFY**:经某 leaf mcp 调几次 → 折叠 job 跑 → `oc_usage counts` 见该 mcp;`checkup --usage` 显示;`resource_pk` 排序受影响。
- **ROLLBACK**:停折叠 job(台账可留)。

---

## 端到端冒烟(全接完后)
1. 标 1 个 tier:0 skill + 1 个 tier:0 mcp → gen-profiles → install-team → 裸用手见货架(E7)。
2. 用几个 skill + 调几次 leaf mcp → `checkup --usage` 资源段有计数(E11a/b)。
3. `resource_pk "<需求>" --kind skill` → 排序受 usage 影响(实测>先验)。
4. 造一个含 secret 的候选 → `promote-learned.py` 被安全底线 block(E10);干净候选过 eval-gate + 人工 YES 才进资源中心。

> 全部 live 项做完后,回填本文件各项 ✅,并把 `resource-model-execution-plan.md` 的 E7/E10/E11 deploy 行标完成。

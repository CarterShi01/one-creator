#!/usr/bin/env bash
# S0 journey — 全新接入(默认远程 L2 经 ssh;OC_S0_HOST=local 测本机)。步骤见 README.md。
set -uo pipefail
SCEN=s0
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

HOST="${OC_S0_HOST:-local}"
PROJ="${OC_S0_PROJECT:-oc-s0-demo}"          # 一次性 demo 目录(远端 ~ 下)
BRAIN="http://$TS_IP:8932"
HAND_HOME="$JC_SANDBOX_ROOT/hand"
REMOTE_HOME="/tmp/oc-e2e-s0-${E2E_RUN_ID//[^A-Za-z0-9_.-]/-}"
mkdir -p "$HAND_HOME"

_r() {  # 在目标机跑(local 直跑;远程走 ssh)
  if [ "$HOST" = local ]; then
    HOME="$HAND_HOME" OC_CC_HOME="$HAND_HOME/.claude" CODEX_HOME="$HAND_HOME/.codex" \
      OC_RUNNER_HOME="$HAND_HOME/.oc" PATH="$HAND_HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" bash -c "$1"
  else
    printf '%s\n' "$1" | timeout "${2:-60}" ssh "$HOST" \
      "HOME='$REMOTE_HOME' OC_CC_HOME='$REMOTE_HOME/.claude' CODEX_HOME='$REMOTE_HOME/.codex' OC_RUNNER_HOME='$REMOTE_HOME/.oc' OC_E2E_SANDBOX_ROOT='$REMOTE_HOME' OC_E2E_ISOLATED_HOME=1 PATH='$REMOTE_HOME/.local/bin:/usr/local/bin:/usr/bin:/bin' bash -s"
  fi
}

# ── S0_WIPE:抹盘(先把 wipe.sh 送过去;它只删 OC 物化,不碰登录态)─────────────
if want S0_WIPE; then
  if [ "$HOST" = local ]; then
    HOME="$HAND_HOME" OC_CC_HOME="$HAND_HOME/.claude" CODEX_HOME="$HAND_HOME/.codex" \
      OC_RUNNER_HOME="$HAND_HOME/.oc" bash "$JC_LIB/wipe.sh" --yes --project "$HAND_HOME/$PROJ" > "$OUT/steps/S0_WIPE.log" 2>&1
  else
    ssh "$HOST" "mkdir -p '$REMOTE_HOME'"
    scp -q "$JC_LIB/wipe.sh" "$HOST:$REMOTE_HOME/oc-wipe.sh"
    _r "bash '$REMOTE_HOME/oc-wipe.sh' --yes --project '$REMOTE_HOME/$PROJ'" 60 > "$OUT/steps/S0_WIPE.log" 2>&1
  fi
  left="$(_r 'ls ~/.local/bin/oc ~/.claude/skills/one-creator/commands/work.md 2>/dev/null | wc -l' 30)"
  if [ "${left:-9}" = 0 ]; then rec S0_WIPE pass "手侧 OC 痕迹已净(oc/命令均无)"
  else rec S0_WIPE fail "wipe 后仍有残留($left 项),见 S0_WIPE.log"; fi
fi

# ── S0_INSTALL:一行自装(v5 验收:POSIX 前导 + 服务端烙印)──────────────────────
if want S0_INSTALL; then
  _r "curl -fsSL $BRAIN/oc | sh" 60 > "$OUT/steps/S0_INSTALL.log" 2>&1
  if _r 'test -x ~/.local/bin/oc && echo ok' 30 | grep -q ok; then
    rec S0_INSTALL pass "curl|sh 一行自装落 ~/.local/bin/oc"
  else rec S0_INSTALL fail "自装失败,见 S0_INSTALL.log"; fi
fi

# ── S0_JOIN:零 env join(烙印回退)——摩擦点如实记 ────────────────────────────
if want S0_JOIN; then
  _r "mkdir -p ~/$PROJ && cd ~/$PROJ && git init -q 2>/dev/null; echo '# s0 demo' > README.md" 30
  _r "export PATH=\$PATH:~/.local/bin; cd ~/$PROJ && oc join" 120 > "$OUT/steps/S0_JOIN.log" 2>&1
  anchor="$(_r "cat ~/$PROJ/.oc/project 2>/dev/null" 30)"
  # Distribution 的当前主入口是方向 × 算子的 2×2（ask/do/result/next）。
  # team/work 等仍可作为显式域兼容入口，但不再拿它们冒充新用户的核心心智模型。
  cmds="$(_r 'ls ~/.claude/skills/one-creator/commands/{ask,do,result,next}.md 2>/dev/null | wc -l' 30)"
  if [ "$anchor" = "$PROJ" ] && [ "${cmds:-0}" = 4 ]; then
    rec S0_JOIN pass "零 env join:锚=$anchor + Distribution plugin 2×2 主入口可发现"
  elif [ "${cmds:-0}" = 4 ]; then
    rec S0_JOIN fail "env 物化成但锚='$anchor'(远端接入语义仍缺?)见 S0_JOIN.log"
  else rec S0_JOIN fail "join 未完成(锚='$anchor' 命令=$cmds/4),见 S0_JOIN.log"; fi
fi

# ── S0_DOCTOR:自检全绿(含注册端点探活)───────────────────────────────────────
if want S0_DOCTOR; then
  _r "export PATH=\$PATH:~/.local/bin; cd ~/$PROJ && oc doctor" 60 > "$OUT/steps/S0_DOCTOR.log" 2>&1
  if grep -q "✓ 探活可达" "$OUT/steps/S0_DOCTOR.log" && ! grep -q "✗" "$OUT/steps/S0_DOCTOR.log"; then
    rec S0_DOCTOR pass "doctor 全绿 + 注册端点探活可达"
  else rec S0_DOCTOR fail "doctor 有红/探活不可达,见 S0_DOCTOR.log"; fi
fi

# ── S0_BRAIN(选跑,花钱):新机自助上手 ──────────────────────────────────────────
if want S0_BRAIN; then
  outp="$(_r "export PATH=\$PATH:~/.local/bin; cd ~/$PROJ && claude -p '我第一次用这套 one-creator,给我讲讲平时怎么用?' --model '${E2E_CC_MODEL:-haiku}' --permission-mode bypassPermissions --max-turns 12 2>&1 | tail -8" 420)"
  printf '%s\n' "$outp" > "$OUT/steps/S0_BRAIN.md"
  # 新用户应先看到统一的人机入口，而不是被迫按内部 Domain 分类。至少要求
  # /do（推进）以及 2×2 中另一个方向入口；显式 /team、/work 不再是通过条件。
  if grep -qE '(^|[^[:alnum:]_])/do([^[:alnum:]_]|$)' "$OUT/steps/S0_BRAIN.md" \
     && grep -qE '(^|[^[:alnum:]_])/(ask|next|result)([^[:alnum:]_]|$)' "$OUT/steps/S0_BRAIN.md"; then
    rec S0_BRAIN pass "新机自助上手指到 /do 与 2×2 配套入口"
  else rec S0_BRAIN fail "上手引导缺失" ; fi
fi

echo "== s0 done → $OUT =="

#!/usr/bin/env bash
# PreToolUse hook(范式预留,hooks.yaml 里 intent:pre-tool / enabled:false)— 能力缺口检测。
# 真"想用某能力却没装"的检测需更深集成(PreToolUse 拿不到"你会想要 skill X"的语义),
# 现状已折进 /do 预演与 /team 咨询。若未来启用本 hook:解析 tool_use 意图 → 比对已开 squad → 提示去 /team 咨询或开关。
# 占位:启用前直接放行(不阻塞、不注入)。
exit 0

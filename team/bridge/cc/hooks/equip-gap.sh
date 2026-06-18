#!/usr/bin/env bash
# PreToolUse hook(范式预留,ambient.yaml 里 intent:pre-tool / enabled:false)— 能力缺口检测。
# 真"想用某能力却没装"的检测需更深集成(PreToolUse 拿不到"你会想要 skill X"的语义),
# 暂以 equip-init/equip-suggest 让 CC 自评缺口代替。落地时:解析 tool_use 意图 → 比对已装 → 提示 /equip。
# 占位:启用前直接放行(不阻塞、不注入)。
exit 0

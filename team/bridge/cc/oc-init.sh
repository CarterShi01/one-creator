#!/usr/bin/env bash
# team/bridge/cc/oc-init.sh — 向后兼容 shim → 统一入口 team/bridge/oc-init.sh,锁 cc。
#
# 逻辑已上提到平台无关的 team/bridge/oc-init.sh(自动检测 + 多平台一键)。
# 本文件保留旧调用路径,行为不变(只投 CC)。想多平台一键 → 直接跑 team/bridge/oc-init.sh。
exec env OC_INIT_PLATFORMS=cc bash "$(cd "$(dirname "$0")/.." && pwd)/oc-init.sh" "$@"

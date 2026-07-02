#!/usr/bin/env bash
# materialize/compile/cc/oc-init.sh — 向后兼容 shim → 统一入口 materialize/install/oc-init.sh,锁 cc。
#
# 逻辑已上提到平台无关的 materialize/install/oc-init.sh(自动检测 + 多平台一键)。
# 本文件保留旧调用路径,行为不变(只投 CC)。想多平台一键 → 直接跑 materialize/install/oc-init.sh。
# render/cc/ → render → materialize → install/oc-init.sh
exec env OC_INIT_PLATFORMS=cc bash "$(cd "$(dirname "$0")/../../install" && pwd)/oc-init.sh" "$@"

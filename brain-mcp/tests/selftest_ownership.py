"""brain-mcp · 上游资源归属旁表的红绿例(实施计划 W2)。

薄封装 `tenancy/ownership.selftest()` —— 逻辑写在模块里(便于单跑),
这里只把它挂进 `run-selftests.sh` 的门。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import ownership  # noqa: E402

sys.exit(0 if ownership.selftest() else 1)

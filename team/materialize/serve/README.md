# compatibility shims

OC 客户端与 bundle 分发的 canonical 实现已迁至 [`distribution/`](../../../distribution/README.md)：

```text
distribution/cli/oc
distribution/bundle/build_bundle.py
distribution/bundle/bundle_server.py
distribution/tests/selftest_bundle.py
```

本目录中的 Python 文件只为旧自动化保留兼容入口，不再接受新实现。

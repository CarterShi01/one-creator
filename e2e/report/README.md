# E2E 运行报告

此目录只保留历史 runner 的本地报告边界说明。当前 `e2e/run.sh` 的截图、时间线和 trace 统一写到
gitignored 的 `output/playwright/system/`。所有按次报告、原始 transcript、日志、cookie、快照和 session
指针都不提交。

需要长期保留的结论应转化为自动化测试、ADR、当前设计文档或 `docs/TODO.md`；单次证据可存放在
外部制品系统。这样可以避免测试凭据、真实业务快照和已过期架构描述进入 Git 历史。

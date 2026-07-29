# Cockpit Runtime Semantic Catalog

这里是 Cockpit 部署机本地使用的语义目录：

```text
imports/   one-creator 构建时导出的核心语义包
cards/     Cockpit 自己拥有的页面与 UI Action 卡
scripts/   同步、校验与确定性合并
.gen/      Panel 运行时加载的 Founder/Partner 目录
```

```powershell
node semantic/scripts/sync-core.mjs ..\one-creator\docs\handbook\.gen\cockpit-core.v1.json
node semantic/scripts/build.mjs
node semantic/scripts/build.mjs --check
```

普通问答只读取 `.gen`，不会运行时访问 one-creator 工作树或 Brain MCP。核心包更新必须显式同步并提交新的 `semantic.lock.json`。

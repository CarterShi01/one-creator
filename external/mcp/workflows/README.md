# external/mcp/workflows — oc-workflows MCP(workflow as tool)

把每个 `workflows/*.yaml` 经 `meta`(name/description/tags)暴露成工具,让 workflow **进 LLM 路由面**
(解"信息交互官 SOUL 硬编码 instantiate shell = 生硬")。

## 工具
- `list_workflows()` → 目录(name/description/tags/inputs/shape)
- `run_workflow(name, inputs, board?)` → 启动。v1(tasks:)=instantiate 落卡(异步,返回 run-id);v2(nodes:)=run 同步执行(返回 state)

## 起 + 注册
```
docker compose -f external/mcp/workflows/docker-compose.workflows.yml up -d
# 注册:Hermes config.yaml mcp_servers 加 oc-workflows: {url: http://oc-workflows-mcp:8934/mcp}
#   或挂到 agentgateway 背后(B 线枢纽)。信息交互官即见 run_workflow。
```

## 信息交互官 SOUL 改法
内容素材分支从「run extract.py + workflow.py instantiate(shell)」改为「调 run_workflow 工具(name=oc-content-intel, inputs={...})」,LLM 据 description/tags 自然路由。底座(引擎/kanban)不变。

底座复用 `workflows/scripts/workflow.py`(不复制引擎),经 subprocess 调。

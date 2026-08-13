# tools/script — 固定业务逻辑(运行时被调用,不是人手动跑的工具)

> `tools/` 其余部分装的是**人手动跑的东西**(注释卫生、一次性迁移、验收 runner、发布脚本)。
> 这个子目录不同:里面的东西**在运行时被 Brain 或 cron 调用**,是确定性的业务逻辑,
> 不需要 LLM 判断,也不该长成一个"域"。
>
> 判据:**要不要有人在终端敲它?** 要 → 放 `tools/` 根;不要、由系统自己调 → 放这里。

## 现在装什么

### reflux 链(学习回流的自动化半边)

```text
cron → oc-reflux-reflect.py → work_reflux_start(Brain MCP)
                                    ↓
                            reflux_adapter.start()
                                    ↓
                            workflow_adapter.instantiate()
                                    ↓
                    workflow.py + oc-reflux-reflect-weekly.yaml
```

| 文件 | 是什么 |
|---|---|
| `workflow.py` | 模板 → WorkItem + root Card DAG 的引擎 |
| `oc-reflux-reflect-weekly.yaml` | reflux 的模板(**仅剩的一份**) |
| `oc-reflux-reflect.py` | cron 包装,调 `work_reflux_start` |
| `workflow_trigger.py` | `call_brain` —— 两条链共用的 Brain MCP 调用工具 |

### idea-top3 链

| 文件 | 是什么 |
|---|---|
| `idea_top3_to_workitem.py` | 拉 top-3 → 建 `project://idea-factory` WorkItem,root 交 cto |
| `idea_top3_to_lark.py` | 直发飞书日报 |
| `idea-top3-cron.sh` · `idea-top3-lark.sh` | 两者的 cron 包装 |

### 自检

`selftest_workflow_workitem.py`(17) · `selftest_workflow_graph.py`(10) ·
`selftest_workflow_storage_e2e.py`(需 backlog binary,否则 SKIP)。
由 `brain-mcp/run-selftests.sh` 一并跑。

## ⚠️ `workflow.py` 是过渡态,不是新家

[ADR 0116](../../docs/adr/0116-workflow-retired-into-team-skill-sedimentation.md) 已把 workflow
从一等概念退役:顶层 `workflows/` 目录、两个 MCP 面(`oc-workflows` / `workflow-ops`)、
`workflow-builder` 角色、10 个模板里的 9 个 —— **全部删除**。

留下这个引擎**只因为 `reflux_adapter` 还硬编码依赖它**
(`WORKFLOW = "oc-reflux-reflect-weekly"`)。它现在不是"编排层",是 reflux 的内部实现细节。

**退出条件**:reflux 真正需要的只是"建一个 WorkItem,root 派给 team-builder,带 source_role +
digest"。等那条解耦做掉(见 [`docs/TODO.md`](../../docs/TODO.md) 的「reflux 解耦 workflow 引擎」),
`workflow.py` 与那份 yaml 一并删除。

**在此之前的纪律:不要给它加新模板、不要给它加表达力、不要让新的调用方依赖它。**
需要"固定计算穿插 agent 推理"的新需求,不要复活这套 —— 见 ADR 0116 的取舍段。

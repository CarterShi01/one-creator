# tools/script — 固定业务逻辑(运行时被调用,不是人手动跑的工具)

> `tools/` 其余部分装的是**人手动跑的东西**(注释卫生、一次性迁移、验收 runner、发布脚本)。
> 这个子目录不同:里面的东西**在运行时被 OC App 或 cron 调用**,是确定性的业务逻辑,
> 不需要 LLM 判断,也不该长成一个"域"。
>
> 判据:**要不要有人在终端敲它?** 要 → 放 `tools/` 根;不要、由系统自己调 → 放这里。

## 现在装什么

### reflux 链(学习回流的自动化半边)

```text
cron → oc-reflux-reflect.py → Contexture `workitem/start-weekly-reflux`
                                    ↓
                       OC App native fixed producer
                                    ↓
                  WorkItem + WorkExecution Card DAG
```

| 文件 | 是什么 |
|---|---|
| `oc-reflux-reflect.py` | cron 包装，调用 OC App 原生固定 producer |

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

reflux 已在 OC App 中完成这个解耦：固定 producer 直接创建 WorkItem 并以稳定 workflow
标记写入 Card DAG。`workflow.py`、其 YAML 和 `workflow_trigger.py` 只剩旧脚本兼容待清理；
不得再新增调用方。

**在此之前的纪律:不要给它加新模板、不要给它加表达力、不要让新的调用方依赖它。**
需要"固定计算穿插 agent 推理"的新需求,不要复活这套 —— 见 ADR 0116 的取舍段。

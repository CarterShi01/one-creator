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

`oc_app/tests/check_reflux_producer.py` 覆盖固定 reflux producer；Idea Top-3 的
生产写入通过 `oc_app_client.py` 调用 Contexture 的 `workitem/create-workitem`。

[ADR 0116](../../docs/adr/0116-workflow-retired-into-team-skill-sedimentation.md) 已把通用 workflow
从一等概念退役。固定 producer 直接调用 OC App Use Case，不再保留兼容 engine 或第二业务写面。

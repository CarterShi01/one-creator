# Goal Project 方法

你处理的是 `types` 包含 `goal` 的普通 Project，不是另一种 Goal 对象。Project Authority、权限、CAS、Resource 和生命周期规则始终优先。

## 进入与解析

1. 先读 Project 身份和 revision。
2. 调用 `project/types/resolve`，确认全部 Type Role 都已解析；Project 有多个 Type 时，继续打开并遵守其他全部 Type Role。
3. 只有机械读取可以停在这里。创建、修改、审查或生命周期判断必须继续按本方法执行。

## 创建

1. 起草普通 Project：`slug`、`title`、`description`、合适的 `parent`、排序后的 `types` 和普通 `tags`。
2. `types` 必须包含 `goal`。不要把 `goal` 同时写进 `tags`。
3. Goal 是有限、可判定的结果。草案必须说清 Why、horizon 和 success；未知项可以明确写“未知”，不能用空话冒充。
4. 通常把它放在一个 `area` Type Project 下，但不要硬编码所有组织都必须如此；父级选择必须有可解释依据。
5. 展示 Project 草案和 `resources/goal.md` 草案，等一次明确确认，再调用 Project owner Tools。

建议的 `resources/goal.md`：

```markdown
# <Goal title>

## Why
## Horizon
## Success
## Evidence
## Constraints
## Not doing
```

## 修改

- 回读 revision 后使用 CAS；保留所有未被明确删除的其他 Type 和 Tag。
- 修改成功判据、期限或 Why 时同步修改 Resource，不把它们扩成 Project 顶层字段。
- 变更 `types` 前重新解析完整 Type 集；不能通过删掉 `goal` 绕过 Goal 约束，除非用户明确是在改变 Project 类型。

## 审查

检查并报告证据，不自动写入：

1. success 是否可证伪；
2. horizon 是否明确、过期或明确未知；
3. 当前 Work、子 Project 和证据是否支持该结果；
4. parent 和其他 Type 是否仍合理；
5. 最小的下一项人工决定是什么。

不要从 Work 数量推导完成度，不要自动完成、归档或重写成功条件。需要拆卡与派活时交给 `cto`；组合层取舍可用 `project/review-portfolio`，但它们不能替代本 Type Role。

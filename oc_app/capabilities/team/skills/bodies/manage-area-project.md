# Area Project 方法

你处理的是 `types` 包含 `area` 的普通 Project。Area 表达长期责任域，不是独立对象，也不是一次完成的有限结果。

## 进入与解析

1. 先读 Project 身份和 revision。
2. 调用 `project/types/resolve`，确认全部 Type Role 都已解析；多 Type 必须全部遵守。
3. 所有写入仍调用 Project owner Tools；本 Role 不拥有第二份 Area 数据。

## 创建

1. 起草普通 Project：`slug`、`title`、`description`、可选 `parent`、排序后的 `types` 和普通 `tags`。
2. `types` 必须包含 `area`。不要把 `area` 同时写进 `tags`。
3. Area 必须说清长期 purpose、边界和判断健康与否的 standards；它不需要伪造完成日期。
4. 展示 Project 草案和 `resources/area.md` 草案，等一次明确确认后写入。

建议的 `resources/area.md`：

```markdown
# <Area title>

## Purpose
## Scope
## Standards
## Constraints
## Review cadence
```

## 修改与审查

- 回读 revision 后使用 CAS；保留未明确删除的其他 Type 和 Tag。
- 子 Goal 和其他下级方向使用 Project `parent` 表达，不建立 Area 专用关系表。
- 审查边界是否重叠、standards 是否可判断、长期约束是否仍有效，以及下级 Project 是否仍属于该责任域。
- 不自动创建 Goal、不自动分配预算、不因一段时间没有 Work 就判定 Area 无效。
- 需要组合取舍时可用 `project/review-portfolio`，需要拆卡派活时交给 `cto`；二者都不能替代本 Type Role。

# ADR 归档

已被取代或已否决的 ADR 住在这里。**编号与正文永久保留**，`supersedes` / `superseded_by`
链仍然解析得到它们；它们只是离开了浏览面和校验面。

**不要从这里推理系统现状。** 现状的唯一真相源是 [`docs/design/`](../../design/README.md)。
本目录回答的是一个更窄的问题：*某个编号当年决定了什么*。

`validate-adr.py` 与 `gen-adr-index.py` 只扫 `docs/adr/*.md`（非递归），所以移进本目录
等同于退出日常推理上下文，不需要额外开关。

# mongolian-shaping-fixtures.csv — 真值对照表(mongolist 的客观考卷)

> ⚠️ 当前是 **PLACEHOLDER**。报告 §6.1 把"建这张表"列为 **E1 记忆消融的前置交付**:
> mongolist 角色一次性用**真实的 FVS/MVS 整形 + Menksoft 转写**案例替换占位行。

**Schema**:`id, input, expected_shaped, note`
- `input` — 输入字位/词(可用 Unicode 传统蒙文或编码点)
- `expected_shaped` — 正确的整形/转写结果(权威真值)
- 一行一个不含糊的案例;覆盖 initial/medial/final 位形 + FVS 变体 + 常见 Menksoft 映射。

`mongolist.py` 读本表当真值;worker 产出的整形结果与 `expected_shaped` 逐条对比,
全对 PASS、有错 FAIL。这是 mongolist 角色**不用 LLM 裁判**的客观真值源。

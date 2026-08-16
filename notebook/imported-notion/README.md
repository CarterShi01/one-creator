# imported-notion(素材库 · L0 原始素材)

> 从 Notion 导入的原始笔记,作为**素材库**长期保留 —— **不是暂存区、不删、不动**。
> 这是学习回路的 **L0(原始素材)**:供未来蒸馏,但原文永远留在这。

## 分层角色(对齐 `docs/notebook-learning-loop.md` 的 L0→L1→L2)

- **本目录 = 素材/原始层(L0)**:导入笔记原封不动,frontmatter `status: material`。
- **`knowledge/` = 蒸馏层(L1),保持空** —— 只放从素材里**学到/提炼**出来的结论,
  由学习回路(`wiki-fold` 等)从素材**提升**上去,**不手动往里堆**。
- 升进 `knowledge/` 的是"洞见",不是搬运原文;**原文永远留在素材库**。

## 内容(2026-06-08 首次导入 · 39 篇 / 3 库)

- [[OurCause--软件类/index|OurCause--软件类]](8 篇)
- [[OurCause--产品类/index|OurCause--产品类]](26 篇)
- [[OurCause--实践大厦/index|OurCause--实践大厦]](5 篇)

## 增量

Notion 里把新页/库共享给 `Hermes-Import` 后,重跑 `python3 scripts/notion-import.py`
(已导按文件名跳过、只抓新的;新 `OurCause*` 库自动纳入)。图片默认不下(`--no-images`)。

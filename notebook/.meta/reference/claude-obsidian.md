---
type: reference
status: in-use
source: https://github.com/AgriciDaniel/claude-obsidian
tags: [reference, in-use, obsidian, knowledge-management]
---
# claude-obsidian

🟢 **在用** · 实际"管理"这个库的手(装在 notebook-manager profile)。

Claude + Obsidian 知识伙伴,落地 Karpathy 的「LLM Wiki」复利库范式。

## 我们用它什么
- **skills**:`wiki-ingest`(摄入)、`wiki-fold`(蒸馏,见 [[dragonscale-memory]])、`wiki-lint`(质量)、`wiki-retrieve`/`wiki-query`(检索)、`autoresearch`/`think`/`save`。
- **混合检索**:contextual prefix + BM25 + cosine rerank(Anthropic 2024.09 研究)。
- **methodology modes**:LYT / PARA / Zettelkasten / Generic(见 [[note-methodologies]])。
- per-file 锁(多写安全)、pre-commit verifier agent。

## 映射到本库
它是「冷知识库」的策展引擎:`imported-notion/`(素材)→ `wiki-fold` 蒸馏 → `knowledge/`(L1)。
本库不锁死它:承重墙是 [[markdown-as-truth|plain-md + git]],claude-obsidian 是可换的"手"。

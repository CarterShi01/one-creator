---
type: reference
status: blueprint
source: https://github.com/zilliztech/memsearch
tags: [reference, blueprint, retrieval]
---
# memsearch

🔵 **蓝本**(借思路)· 从 OpenClaws 记忆系统抽出开源。

## 我们借什么思路
- **Markdown = 真相源,Milvus(向量)= 可重建缓存**;索引可删可重建。
- 蒸馏由 `min_interval_hours` 节流(周期触发)。

## 映射到本库
"**索引是可丢弃影子**"范式 → 本库 Phase B 真要加向量检索层时,保持向量可丢、md 唯一真身,胶水不依赖其非可移植特性。

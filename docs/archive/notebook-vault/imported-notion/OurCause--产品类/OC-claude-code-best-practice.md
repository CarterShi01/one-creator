---
title: "OC-claude-code-best-practice"
notion_id: "35d08ef2-b670-80fc-a0d7-f50f421be6da"
source_url: "https://app.notion.com/p/OC-claude-code-best-practice-35d08ef2b67080fca0d7f50f421be6da"
created: "2026-05-11"
last_edited: "2026-05-11"
imported: "2026-06-08"
tags: [imported-notion, "ourcause/OurCause--产品类"]
status: material
---

# OC-claude-code-best-practice
####################
Round1
1. 从这个仓库，你能学习到，claude是怎么省成本。
1.  我之前在一个项目中，试着按照自己的理解，关于省成本和开发流程做了一些事情，具体如下：
  1. 核心思路：依据“分层抽象，接口树”思路，做索引压缩。
  1. 具体：前2后4，前2是navigate+plan，后4是：更新Interface+Design+readme+Progress，Skills是可选（积累多次会话才使用）。 》〉 后4总是遗漏，所以有什么方案解决，比如workflow中required node？？？》〉未来试试
  1. 1个逼近设计goal，代替现在的全局goal，从产品角度，一步步逼近（按照产品逼近思路）。然后交给PM agent去独立完成，对么？？？ 》〉》定义我们现在要做什么
  1. 1压缩：要做的 和 已经做的，求DIFF。 总结压缩对齐整个项目目标，生成当前任务推荐，和聚焦新的需求，用于多llm切换和当前目标明确。 其实也是Issues产生的根本。>> 设计的数据流一定要想明白，想清楚。
1. 你能介绍下cluade code的skill体系，以及他的懒加载。 我的Readme Design
Interface也是为了当代码库变大了以后，每次迭代或问问题时，能快速知道我要看哪里代码，但是随着我的代
码库增大，这些文件本身也会变多，我怎么让他们也利用懒加载技术

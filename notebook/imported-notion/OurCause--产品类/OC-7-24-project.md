---
title: "OC-7*24-project"
notion_id: "36908ef2-b670-8076-9cf4-c7ffc5d26f6b"
source_url: "https://app.notion.com/p/OC-7-24-project-36908ef2b67080769cf4c7ffc5d26f6b"
created: "2026-05-23"
last_edited: "2026-05-23"
imported: "2026-06-08"
tags: [imported-notion, "ourcause/OurCause--产品类"]
status: material
---

# OC-7*24-project
是否需要人介入，介入的方式，本身是一个事件object。 比如让人去联系打电话给其他人，比如去跟谁交互，等等。 我需要一个新的微信号
Cc写代码时的 insight怎么回传给我，怎么让我做决策？ 这就看你的issue切的有多细，能实时作为一个review给你返回回来
把实现chatgraph的经验记录总结下来，作为idea分析实践的最佳经验，记录在我的知识库中，让蒙古文ai成为第一个实验项目！
整个chatgraph在大的框架里承担什么角色？


偷api key的方法： pro账号转换auth token key，然后腾讯云定1个月海外云机器，作为实例委托部署机器或者开发机，这样即使封号，损失也非常少，又可以无限用api key。
Chatgrap有client版本，也有通过远程控制的 云部署版本，未来7*24小时，要利用后者去做。 Idea-factory，提供idea，云部署版本执行，然后关键人工review步骤由openclaw组织的节点传递出来，做交互

！！！部署的服务自动流水线创造出来的画布和对话，也要保留并且可以remote可视化。用于审查整个结果

自动化运行起来后，可以选择是否把distill加入review流程。  Chat-graph优势就是这套评估和调试和经验积累系统！
###########
我必须把openclaw这样类似的东西联动在我的软件内，否则怎么接入别人的系统？？—-法务怎么用？？

###########
评价机制
7*24项目
怎么设计一套更大的自我评估进化机制，甚至自动化机制，在系统按照老的方法论跑的过程中，不断调优各个阶段的方法论和知识库。
自己进化抽取知识库？
我现在这套调试 部署流程打通本身，就是一个能保证可进化的机制。如果再加上ab bench case的设计，那么肯定能形成一个非常好的自我进化机制

###################
关于mcp function的knowledge封装（把数据和逻辑封装进去）
现在，我脑海里有一些想法，关于Knowledge Hub应该添加一个重要的Function Serverless。但是我还没有形成完整的解决方案和清晰
的哲学抽象，以及简明的用户交互使用逻辑。
我想和你做深入的探讨，只是探讨，一起思考这些问题。
我的这些零散的想法和思考如下：
把不属于agent推理的逻辑抽出去，包成微服务，也作为一个skill，是skill嵌套这skill。 也许数据和代码的抽象就是通过serverless function mcp的形式解耦的. 它和skil是同等级的抽象。
这是一个极其高明的解决办法！！！ 把数据和程序逻辑，封装在一个mcp serverless里面。 甚至未来可以用自然语言编程，去完成这个serverless的发布部署。
！！！所以不应该仅仅是idea publish，应该是 idea 和 mcp function publish。是一个更高级的抽象
所以tool里面应该有另一张，就是mcp function ，这项应该放在知识库里面还是工具库？ 我觉得工具库更好！！！
而且有个要求，就是mcp function默认是无状态的服务。
所以发布tool的能力，应该放在tool hub这个tab下，具体使用的集群，应该是infra center管理。
发布创建tool，可以完全基于claude code，让用户自然语言编程，完成tool的测试和集成！ Mcp function依赖的基础设施，应该在infra center里面的docker版本封装，提供一层新的协议层，让llm知道这个docker有哪些基础设施能力。这样就可以自然语言编程去完成mcp tool的集成，测试和发布。
所以coding tool和terminal是chat-graph里面除文件笔记以外的二等公民。
至此解决了，idea-eval和idea-factory同chat-graph的关系问题！！！
现在想想，如果是StockWise项目呢？？
也是这么构建么？？？
缺点是什么？？  如何把这个积累的经验，直接合成发布为商用的服务？？ 要求性能，完整性，可读性
用AI agent编码AI agent的问题？？？
这是个伪需求？？！！！
其实一旦原有流程调通，就具备了调动github cc action的能力，也就意味着能几乎零成本编写软件的能力。
所以刚才上面讨论的。 仅仅是给非编码工作者，提供封装它的数据和处理流的能力！
是不是应该放在knowledge hub里面更合适。 Tool是公共的基础平台的工具。 Knowledge hub分为公用和私用。刚好符合这一理念！
所以他们不用走chat-graph原生的项目，可以让他直接写代码。  如果我想实现成inbuilt项目，也可以实现。 但是太过复杂，不够薄！
其实这就是自然语言编程本身！ 进去了一个概念循环，等系统发展到了那天再做考虑！
分界线衡量的标准：是否围绕私有化数据为核心，逻辑只是很薄的一层。 是否要发布给其他人用！
如果某天，chatgpt agent内部能极速根据用户需求，写一个超级复杂的程序，计算完成之后，再返回处理结果。 那就只剩下上下文的问题了。只要你给的上下文足够大，就能实现。
这就更凸显了，我这个产品在终局世界的定位，核心是人的处理能力！！！包括 输入能力 过程理解能力   结果可信力 中间的可介入能力
从最简单出发！！
Less is more！！！
Less is more！！！
Less is more！！！
所以idea-*项目，直接由鸡来孵化。 StockWise 蒙古AI项目，更是由鸡来孵化。  等未来有很薄的，想要封装的服务，再注册function knowledge
取名字就叫function，是最基础的东西！！！
打包发布能力，这一期不做，只做能下蛋的初版鸡🐔🐔🐔🐔🐔🐔
怎么定义这个能下蛋的鸡🐔🐔🐔🐔：对于我这个角色，就是能拆分项目，写代码。
对其他纯知识工作者，就由他们自己来构建属于他们的skill

甚至chat-graph内甚至推荐用户生成一个function。

---
name: architecture-review-rubric
description: 当 architect 角色要评审一个设计/选型/接口契约(自己的或别人提的)时,用本 skill 拿结构化 rubric 逐维过——可逆性、降级路径、契约清晰度、边界/最小权限、复杂度预算、可观测性、与现有架构一致性、glue-only(先找开源)。每维给 通过/风险/缺口 + 证据,收敛成 ADR 草案。architect 拥有。把 OC 的架构信条(可逆先于聪明、凡跨边界必有降级、能复用绝不自研)变成可复核 checklist,补 wshobson/VoltAgent 把"设计"与"架构评审"分开的实践。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [architecture, design-review, adr, reversibility, glue-only]
---

# architecture-review-rubric

architect 评审设计/选型/契约的**结构化 rubric**。把 OC 架构信条变成逐维 checklist——既审别人提的方案,也自审自己的设计(对齐"设计↔评审分离"实践,wshobson/VoltAgent 都把 architect-reviewer 单列)。

> 这是 methodology(配 `write-adr-from-decision`/`write-design-doc`/`mcp-builder`/`diagramming` 用);评审收敛后产 ADR。

## 何时用
- 评审一个架构方案/选型/接口契约(架构类卡 DoD = 附 ADR);
- 自己出设计前先自审一遍;
- 看见某改动**跨了边界**(供应商/网络/进程)要确认降级路径。

## 维度(逐条给 通过/风险/缺口 + 证据 file:line 或方案段落)
1. **可逆性**(OC 第一信条):锁不锁死?换供应商/换实现的成本多大?两方案选**可逆**那个——一人公司没回滚预算。
2. **降级路径**:凡跨供应商/网络/进程的边界,provider 挂了怎么办?**无 fallback 的契约 = 把单点故障写进架构**,缺即风险。
3. **契约清晰度**:对外接口的输入/输出/错误码/版本/降级是否写成可评审文档?(配 `mcp-builder` 审 MCP 工具面契约)
4. **边界 + 最小权限**:职责边界清吗?有没有权限上移/一个组件管太多?跨角色交接点明确吗?
5. **复杂度预算**:这复杂度**值吗**?有没有更简单的解?自研的部分证明了"找不到现成件"吗?(接维度 8)
6. **可观测性**:出事看得见吗(日志/指标/健康探针)?failure 是显式的还是静默的?
7. **一致性**:和现有架构/约定/`docs/design/` 现状一致吗?引入新范式有没有理由(还是该复用既有)?
8. **glue-only(OC 总纲)**:能用开源/原生(Hermes/CC/社区)就别自研;"自研一个模块"的冲动先停下找现成件——选型走 PoC 不走 PPT(拿真实样例调用/截图定,不靠宣传页)。
9. **收敛产 ADR**:评审结论 → `write-adr-from-decision` 出 ADR(MADR + AgDR frontmatter),ADR 的"为什么"挂产品锚点(`prd_ref`),并回链看板卡;现状变化同步 `write-design-doc`。

## 纪律
- **可逆 > 先进**(信条):两个方案选可逆的,锁死成本远高于少拿一点性能。
- **凡跨边界必有降级**:没 fallback 不放行。
- **只设计/评审,不写实现**:结论交 dev/frontend 落地,不亲手写大段代码;不写测试(qa)。
- **决策即 ADR**:架构类结论不留在脑子/聊天里,落 ADR + 回链卡(可追溯)。
- **先证明找不到现成件**再批自研(glue-only 护栏)。

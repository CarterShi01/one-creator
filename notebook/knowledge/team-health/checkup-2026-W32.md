# 团队整队形 · 2026-W32

> 本轮为 prescribe 步(基于 t_950a9a7d diagnose 的诊断清单 + 本轮 live roster/resources/hands 复核)。
> 纪律:只产建议、不自改 —— 本轮绝不 `team_apply`。创始人 review 后把某条交回 team-builder 才动手。

## 本周 7 条优化建议(按 high/medium/low 分档计数)

- **high ×3**: sug-01(修 designer .gen 属主解锁体检) · sug-02(删 throwaway 验证件) · sug-03(knowledge-hub/monge-ai 建 squad)
- **medium ×3**: sug-04(删算法练习孤儿 squad) · sug-05(designer 描述收薄) · sug-06(codex 手仍 planned)
- **low ×1**: sug-07(meta 部门偏胖复核)

---

## 逐条(维度 D1-D5 / 目标 / 动作 / 理由 / 优先级 / 我的判断)

### sug-01 · high · scope · 修 designer .gen profile 属主解锁自动化体检
- **维度**: 工具链/元(D 跨维根因)
- **目标**: 让 `gen-profiles` 不再 PermissionError,恢复 resource/usage/roster 三模式自动体检
- **动作**: `chown -R hermes:hermes /one-creator/team/.gen/profiles/designer`(宿主跑,非容器)→ 重跑 `team_checkup(resource)`
- **理由**: 该目录 `root:root`(755),进程以 `hermes`(uid 1003)跑 → 抛 PermissionError。这是 diagnose 步三模式全败的**根本阻断点**,不修则后续每次自动体检都哑火。
- **我的判断**: **最该先处理**。一条命令、零风险、解锁全部后续自动化。属主错配是一次性环境债,修完即永久恢复。

### sug-02 · high · disable · 删 throwaway 验证件 mcp-canary(role) + dify-canary(mcp)
- **维度**: D3(resource 孤儿/遗留)
- **目标**: 清掉验完即删的接线验证件
- **动作**: roster.yaml 删 `mcp-canary` 角色块;resources.yaml 删 `dify-canary` 条目 → `team_apply`
- **理由**: diagnose 已标记二者为 throwaway 遗留,本轮 `roster_read` 确认仍挂在真相源。`dify-canary` 还指向私域端点,占位无业务价值。
- **我的判断**: 纯清理、零业务影响,门户生成器已报 2 orphans 即为此类。可直接交我执行。

### sug-03 · high · describe · knowledge-hub 与 monge-ai 缺 squad,建 squad 让 mongolist 真正投影
- **维度**: D1(项目缺 squad / 角色未接线)
- **目标**: 让两个无 squad 项目进入 OC 治理面,接通 mongolist
- **动作**: 为 knowledge-hub 建 squad(启用 notebook-gardener/notebook-synthesizer 等项目级角色);为 monge-ai 建 squad(启用 mongolist)
- **理由**: `roster_read(squad=...)` 确认两项目无 `squad.yaml`。`mongolist`(roster 里 `project: monge-ai`)因无 squad 完全不投影 = 接线断;knowledge-hub 同理缺治理面。
- **我的判断**: high 因它让已建角色变可用(mongolist 建了却没通电)。需确认两项目是否真要进 OC 治理;若只是临时实验可降级。

### sug-04 · medium · disable · 删算法练习遗留 squad 目录
- **维度**: D3(squad 孤儿)
- **目标**: 清掉无对应 roster 角色的 squad 缓存
- **动作**: `rm -rf /home/hermes/.hermes/projects/algorithm_practice`(仅 squad 缓存,非 roster)
- **理由**: 该 squad 目录存在,但 roster 中无 `algorithm_practice` 角色(diagnose 提的 hyphen 版早已清理,这是 underscore 孤儿)。空占目录、误导。
- **我的判断**: 低风险清理。注意:diagnose 提的 demo/oc-content/oc-e2e-demo/oc-modeb-demo-win 等 **本轮已确认不在 roster**(已清理),无需再处理。

### sug-05 · medium · sharpen · designer 描述偏薄,补齐【交付物】/【不做】
- **维度**: D2(描述质量 → 路由精准度)
- **目标**: 让 designer 描述对齐 roster 公约,提升路由准确率
- **动作**: 重写 `designer.description`,加【交付物】/【不做】,明确与 frontend 分工(设计稿 vs 实现)
- **理由**: designer 当前 description 仅 "UX/UI 设计:交互、视觉、信息架构、可访问性",而 roster 其他角色均带【交付物】/【不做】边界。薄描述影响路由与职责边界判断。
- **我的判断**: medium;非阻断,但属低代价提质。可并入 sug-03 的同一轮 `team_apply`。

### sug-06 · medium · add · codex 手仍 planned:3 个 codex 角色空置
- **维度**: D5(执行手可用性)
- **目标**: 决定 dev-codex / code-reviewer-codex / office-docs-codex 的去留
- **动作**: **需创始人决策** —— 接通 codex 手(按 runbook 在 Mac 物化 bundle + 探活 :8930),或将角色描述标 "(codex 手未接入,暂不可派)"
- **理由**: `team_hands` 显示 codex=planned;这 3 个角色 `hand: codex`,派活链路通但物化未落 = 空置。长期空置会误导路由把活派给执行不了的席。
- **我的判断**: 这是**决策项不是机械清理**,我不代创始人拍板。建议先标 provisional 防误派,再排期接通。

### sug-07 · low · scope · meta 部门偏胖(10 角色),审视 finance/support/ops-finance 合并
- **维度**: D4(部门平衡)
- **目标**: 评估单点薄角色是否合并
- **理由**: division 计数 meta=10 最胖,finance(ops-finance)与 support(ops-support)为单点薄角色,与 knowledge-work 插件高度重叠。
- **我的判断**: low;勿拆勿急,放季度复盘。**不建议本轮动**——合并涉及跨项目 squad 引用,风险大于收益。

---

## 总评

团队健康度:**结构基本健康,但被一个环境债卡住自动化体检**(designer .gen 属主 root → gen-profiles 全败),且有两个项目(knowledge-hub/monge-ai)缺 squad 使已建角色(mongolist)不投影。这些都不是角色设计缺陷,而是**接线/清理债**,修正成本低、收益高。

**最该先处理**: **sug-01**(修 designer .gen 属主)—— 一条 `chown` 命令、零风险,解锁全部后续自动化体检;之后 sug-02/sug-03/sug-05 可合并一轮 `team_apply` 一并对账。sug-06 需创始人决策,建议先标 provisional 防误派。

> 全部 7 条已写入 `$HERMES_HOME/projects/one-creator/.oc-suggestions.json`,门户 Team→Health 已生成(red-dot + 每条「复制给 team-builder」按钮)。本轮未做任何 `team_apply`。

# S2 · 手内拆卡 → 看板 → 双手消费(流程面)

**对应创始人场景 2**:在 CC/Codex 里直接切分活形成 OC 看板,再在 CC/Codex 中消费。

**旅程**(真项目;S0 先行):
1. CC 座舱 `/work plan` 拆 3 卡 DAG(含依赖)——含糊授权复测(J10/bug B 修复验收:先验面+显式确认)
2. recall_board 验 DAG 结构与依赖边
3. **跨手消费**:本机 CC 领卡① · Windows codex 领卡②(danger-full-access 姿势)
4. 卡③依赖解锁自动 ready → 任一手收尾
5. 板与 git 工作树产物对账(卡验收标准 ↔ 实际 diff)
6. 座舱操作面:comment / cancel(带 board 参数,防 no-roots hang)

**核心断言**:单写者(手永不直写板)、run-id 守卫、依赖解锁时序、跨手不串卡、产物对账。
**预算**:~$8(3 卡真干活)。**journey.sh 待 S1 绿后授权编写**。

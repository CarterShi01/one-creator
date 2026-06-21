# team/discuss/ — 议事面(deliberation plane,ADR 0032)

**独立的一条运行态线**,不属 team-ops。区别钉死:

- **team-ops/**(治理):operate **ON** the team —— 管 team 本身(发现/评估/vet/体检/下线能力)。
- **discuss/**(议事):operate **WITH** the team —— 召集若干**真 profile** 就一个开放问题轮流辩论、收敛出会议纪要(memo),不必产出可执行卡。

和 cto 编排(用团队干活)、equip(配能力)是**并列的"面"**,各自一条线。

## 内容
- `oc-discuss.py` —— council 驱动器(ADR 0032 借身份 + 搬记录本;ADR 0033 走公开 `hermes -p <role> chat`)。chair 主持 + panel 真 profile 轮流发言 → 收敛 memo → 回写卡 result + reflux + 飞书。

## 入口 / 接线
- 手侧:`/team discuss <议题>`(team.md F 段薄包装)。
- 大脑:`team_discuss(chair="team-discuss", …)`(brain-mcp,cockpit-only)→ 建议事卡(skill=discuss)。
- 执行:dispatcher → `brain-mcp/bridge.py` 按 skill 分流 → 起 `team/discuss/oc-discuss.py --card-worker`。
- 默认 chair = `team-discuss` profile(议事面对齐角色)。

## 铁律(ADR 0032)
议事只产 memo,不派活、不写 board 结构(单写者不破);辩手保有全能力但按会议纪律不启动真工程;真派卡等方案定了走 `plan_commit` + 创始人门。

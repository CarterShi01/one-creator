# Ambient — 我的物理世界（声明式 · 真实数据）

> 本地文件（gitignore，不进 GitHub）。大脑的「态势感知官」读它，结合我当下要做的事给规划提案。
> 来源：人设/人际取自 idea-factory `config/founder.json`；机器/OC 能力取自 OC 项目现状。
> 更新日期：2026-08-27

## 人设 / 状态
- 角色：一人公司创始人；**10 年资深全栈程序员 + 10 年产品经理**（能独立写代码，也能定义产品/需求/定价/GTM）。
- 目标：AI 时代做「**超级个体**」（one-person company）。
- 常驻：中国北京；**英语好** → 可做面向全球/英文市场的 SaaS，不局限国内。
- 启动资金：约 **6 万人民币（自有，非融资）**。含义：① 不烧钱买量获客；② 养不起团队/重资产；③ 靠手艺（自己写代码）+ 现有人脉低成本启动；④ 要早期就能收钱，或极低烧钱跑很久。
- 独占优势（语言/区域）：**一半家人在内蒙古、说蒙语**（中文不太好）→ 对蒙语/内蒙古/跨蒙汉场景有母语级理解 + 天然信任渠道。蒙语 NLP/翻译/内容/本地服务近乎空白市场，是他人难复制的护城河。天然汉/蒙双语 + 英语好。
- 硬约束：一人执行，MVP 必须一人 **2 周–2 月**可做出；**有渠道的方向 ≫ 无渠道冷启动**；避开重合规/牌照/硬件自研/需大团队长周期烧钱的方向。

## 人际关系（可低成本触达的人脉）
- **安全/云厂商销售（若干）** → 企业安全/云的采购侧与渠道；适合 B2B 安全/云、需企业销售引荐的方向。
- **做海外硬件出海销售的朋友**（如传呼机等）→ 海外（含中东）市场 + 硬件出海链路；适合跨境/出海 B2B、硬件配套软件。
- **医生** → 医疗一线真实痛点 + 早期验证（医疗合规门槛高，谨慎）。
- **心理学教授** → 心理/精神健康专业视角 + 研究背书 + 早期验证（避开诊断/医疗器械红线）。

## 工作 / 系统构建环境

### 机器架构（我做 OC 用的 4 台 · 同一私有 tailnet · 不写 IP）
1. **Ubuntu 开发/主控机（新加坡云）** — 跑 OC App、Storage、Hermes Resident Provider、Claude Code 与 one-creator 开发；**设计权威 + repo 权威**；Cockpit / Hermes WebUI 都在这台。
2. **Mac（本机笔记本）** — 主力交互机；经 tailscale 上 webui 看板 / notebook。
3. **iPhone** — 移动操控（Happy 操控 Claude Code）+ 飞书通知/审批。
4. **Windows VPS（新加坡）** — Codex 第二只手（执行/worker）；装 app/登录态/四层 MCP（浏览器/UIA/computer-use）；对 repo 只读。
> 另有：北京一台**暴露测试 VPS**——不进核心 tailnet、对 GitHub 只读（隔离区，不算核心 4 台）。

### OC 系统能力（我手上的「一人公司 AI 操作系统」放大器）
OC = glue-only 缝在协议三角（AG-UI/MCP/A2A）上：**接入体验 + OC App 单一门面 + 领域公民 + Storage 托管**。Hermes、CC、Codex 是平级 Hand；Hermes 另以 Resident Agent Provider 身份处理外部交互和定时触发。当前能力（按价值排序）：
1. **团队管理 + 工作编排**：team as-code 名册；Kanboard 管 Task/DAG，Prefect 管自动化，Omnigent 集中管理 Hand/Host/Session；Hermes/CC/Codex 经同一 OC App MCP 业务面协作。
2. **学习回流**：`/learn` 人工策展 + 每周 reflect 把踩过的坑炼成可复用 skill 回脑。
3. **Resident trigger pipeline**：Hermes 承接 Gateway、外部事件与 cron 触发，业务 mutation 回到 OC App authority。
4. **标准、记忆与数据托管**：ADR（架构决策）· notebook（思想）· **ambient（物理世界，即本系统）** · 信息交互官（飞书 IM 进出）· workflow 定义层 · Storage Catalog/Central Desk。

## 投资 / 财务
- 目前只声明启动资金 **6 万人民币（自有）**，见「人设」。其余持仓/敞口待补。

## 其它（待补）
- （任何"规划前该知道"的物理世界事实）

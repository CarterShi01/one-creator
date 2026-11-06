# `n8n/` — Resident Hermes 边缘事件自动化 Provider

> 7 类执行载体里的 **D「常驻/事件驱动」**——CC 做不了的那一类(CC 请求驱动+短命)。
> 历史总表见 [`super-team-map.md`](../../docs/legacy/super-team-map.md)。命中对外/花钱 → L6 七类硬门(super-team-map §6.2)。
>
> 生命周期归 Resident Hermes：当前只有 `resident-hermes` 一个真实消费者，因此不满足
> Substrate 的多消费者准入条件。归属 Hermes 只表示谁维护这个可选 Provider，不把 n8n
> 提拔成大脑、任务编排器或业务真相源。

## 是什么 · 为什么 CC 替不了
**n8n = 自托管的可视化工作流引擎**:常驻监听 **webhook / 定时**,把"A 系统发生的事"接到"B 系统该做的动作"。
- **CC 替不了**:CC 是被调起→干完就退,不常驻、不监听事件。n8n 7×24 守着,事件一来自动跑。
- **fair-code 许可,Docker 一行自托管,免费**;引擎本身**不耗 LLM token**(除非用它的 AI 节点);每个节点接哪个服务,就配那个服务的 key。

## 它是 Resident Hermes 的边缘 Provider，不绑单一 role
n8n 执行的是**跨系统胶水**，由 Resident Hermes 中相应角色触发和消费：
- **cto / chief-of-staff** — 运营自动化总编(日报、监控、跨系统编排)
- **growth** — 增长自动化(新用户欢迎、激活提醒、裂变触发)
- **support** — 客服路由(反馈分类 → 建卡 → 通知)
- **devops** — 健康检查告警

## 场景举例(具体)
1. **用户反馈闭环**:小程序提交反馈 →(webhook)→ n8n 分类 → 建 Kanban 卡派 support/pm + 推飞书群。
2. **内容发布流水**:content-writer 草稿入库 →(定时)→ n8n 调 `image-gen` 出图 → **推飞书等创始人 YES(HITL 节点)** → 通过才发 `wechat-mp` 公众号草稿。
3. **监控告警**:每 5 分钟 ping monge-ai 健康检查 → 异常 → 飞书 @创始人 + 建 devops 卡。
4. **数据日报**:每早拉 `posthog` 昨日新增/留存 → 汇总 → 飞书推 chief-of-staff 简报。
5. **新用户欢迎**:注册 webhook → 发欢迎(企业微信/短信)→ 24h 未激活 → 自动提醒。
6. **支付对账(将来)**:微信支付成功 webhook → 记账 + 通知 finance(**收款=money 门,人工复核**)。

## 与 Hermes Kanban 的边界(互补,不重叠)
- **n8n** = 系统间**事件总线 + 常驻定时**(无脑的、确定性的胶水)。
- **Hermes Kanban** = 跨角色**任务 DAG 编排**(要 LLM 判断的协作)。
- 衔接:n8n 流程里**建 Kanban 卡**把活交回大脑;大脑产出后可**触发 n8n webhook**执行对外动作。
- L6:n8n 流程命中对外/花钱,**插一个"等创始人 YES"节点**(飞书审批),不自动放行。

## 接法(已配,待你起服务)
服务由 `hermes/providers/n8n/compose.yaml` 声明，只由独立 Hermes lifecycle 渲染；`profiles:[n8n]` 默认不起，
只有 `hermes/mock/operate.py ... --enable-n8n` 才会启动，绝不进入 Core stack。
- Hermes 侧：① 私有 mock 网络触发 `http://n8n:5678/webhook/<path>`；② 将来若引入 n8n-MCP，也由 Agent 自己持有连接。
- 凭证:各第三方 key 存 n8n 自身**加密 store**(由 `N8N_ENCRYPTION_KEY` 加密,不进本 repo)。

### 起服务(⚠️ = L6"改正在跑的栈"硬门 → 由你执行)
```bash
# 1) 生成加密钥写入 root ./.env(gitignore;务必随 .env 备份,丢了存量凭证全失效)
echo "N8N_ENCRYPTION_KEY=$(openssl rand -hex 24)" >> .env
# 2) 起服务(profile 门控,不影响默认栈)
python hermes/mock/operate.py up --env-file /private/mock.env --enable-n8n --confirm-runtime
# 3) 配工作流:开 http://127.0.0.1:5678(VPS 经 SSH -L 5678:127.0.0.1:5678 转发)建首个 workflow
# 4) 钉镜像 digest(去漂移):docker compose pull n8n → docker inspect 取 sha256 回填 compose 的 image:
```
> 上线前**核对 n8n 最新稳定版 + 钉 digest**(compose 现为占位版本)。命中对外/花钱 → 流程里插"等创始人 YES"节点(L6,见 super-team-map §6.2)。

**状态**:服务已配,待起(除蒙语 3 手外,杠杆最高的非 CC 通用手)。

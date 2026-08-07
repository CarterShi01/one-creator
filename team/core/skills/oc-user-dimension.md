---
name: oc-user-dimension
description: OC 的多项目组织(Hermes 实例/user/profile/workspace 四层不能混)+ 用户维度(单租户多成员:声明期不分区、运行期恒有唯一 owner;User/Principal × Role/Profile × Hand/Engine 三根正交轴;X-OC-Principal 入口必剥;contextvars 不改 os.environ)。碰多用户、身份隔离、profile vs workspace、team infra 归属这类活先读这个。原是 CLAUDE.md 常驻段,渐进式暴露重设计(2026-08-07)搬到这里按需读。
version: 1.0.0
license: internal
metadata:
  hermes:
    tags: [architecture, multi-tenancy, identity, system]
---

## 多项目组织:一个 Hermes 资源脑、N 个 workspace + 两层记忆

**四层别混(成本/数量天差地别):**
- **Hermes 实例** = 资源管理/记忆/可选协调的常驻服务 → **不为任何项目重启**。
  这不表示每个 Task 都以 Hermes 为主;Task 的 coordinator 可空或是别的 Agent。
  > ⚠️ 2026-08-04 补的限定:这条的论据是"跨项目复利",管的是**项目**轴。
  > **用户是另一根轴** —— 跨用户没有复利可杀。多用户下每人一个家
  > (`hermes-home/users/<user>/`),是否配独立执行容器由 `OC_MULTI_HOME` 决定,
  > 与"不为项目重启"不冲突。
- **user(家)** = 一个人的身份边界:记忆 / 会话 / 凭证 / 项目物化 / 归属 → **每人 1 个**。
  它是 profile 的**上一层容器**,不是 profile 的一种。见 §用户维度。
- **profile** = **角色席位**(SOUL+skills+模型),物理住在家里(`profiles/<role>/`)→ 由
  `team/core/roster.yaml` 声明、物化下来,**跟角色走不跟人走**。
  ⚠️ profile 是**状态隔离,不是文件系统沙箱**(它不阻止 agent 访问目录外;MCP 还可能跨界泄漏),真隔离靠 sandbox / terminal.cwd 纪律或独立实例。
- **workspace** = 当前工作目录(= 某个项目 repo,`terminal.cwd`)→ **每项目 1 个**,webui 里随手切。**切 workspace = 同一个脑换个目录干活,不是开第二个脑。**

→ **多项目用 workspace(每 repo 一个),不用 profile;profile 只为换身份。** "每项目一个 Hermes/profile" 是反模式(浪费 + 杀掉跨项目复利,且被社区/维护者实践推翻)。

**两层记忆(全行业一致 —— Cline/Continue/OpenHands/Mem0/Letta + Hermes 维护者都这么切):**
> **全局/共享层**(你是谁、偏好、跨项目约定、可复用 skill)+ **每项目/隔离层**(项目上下文、代码、决策、会话),**冲突时项目层优先**。

落地到 one-creator(谁放哪):

| | 全局/共享(跟你走) | 每项目/隔离 |
|---|---|---|
| 内容 | 用户画像、偏好、跨项目约定/教训、可复用 skill/tool/config | 项目上下文、代码、决策、会话、进度 |
| 放哪 | `hermes-home/memories`(USER.md/MEMORY.md/runlogs)+ **one-creator repo**(声明的 skill/tool/config) | `oc-hands-workspace/<project>/`(代码 + 决策 + repo 内 AGENTS.md 上下文)+ 各自 session |

**反模式:** ① 每项目一个实例/profile;② 以为 profile 能隔离文件系统;③ 把项目细节灌进全局 MEMORY(跨项目污染——头号反模式);④ **用 profile 表达用户**(见下)。


## 用户维度(单租户多成员)

**一句话:除 team infra 外,一切运行期资源按用户切;用户轴挂在 `HERMES_HOME` 层级,不挂 profile。**

判据一条:**声明期的不分区,运行期的归人。**
- **声明期**(人写进 repo、评审、版本化、越共享越值钱)→ 不分区:
  roster/resources/hands、infra 能力注册表、project/goal/area 声明、schema 与标准。
- **运行期**(系统跑出来的、无界增长、串台即事故)→ 恒有唯一 owner:
  WorkItem、Card/Run、cron、会话、记忆、凭证、项目物化、手(admission token)。

**为什么用户轴不能是 profile:** `team/core/hands.yaml` 把 profile 定死为
`hermes-home/profiles/<role>` —— profile **就是角色**(roster 今天 30 个),且它是**分发单元**
(内容件是拷进去的)。把用户也压上去 = 30×N 份物化,还会逼着 team infra 按用户分叉,
与上面那条判据自相矛盾。

**正解是读懂既有布局:** Hermes 里「切 profile」本来就是「换一个 `HERMES_HOME`」
(`brain-mcp/bridge/sourcing/oc-reflux-reflect.py`),而 profile 物理住在家里面。
家可嵌套,用户是 profile 的**上一层容器**:

```text
hermes-home/_platform/           ← 平台层:用户表 · 归属旁表(不属于任何用户)
hermes-home/users/<user>/        ← 用户家:memories · sessions · cron · claude-code · projects
  profiles/<role>/               ← 角色席位,从共享 roster 物化
```

切用户与切角色**是同一个 env 机制的两个嵌套层级**,零新抽象。

**三根正交轴**(ADR 0081 三轴 + 第一根;A2A 那根本来就没启用,ADR 0091 一并收掉):
**User/Principal**(归属与隔离)× **Role/Profile**(职责)× **Hand/Engine**(执行席位)。

> ⚠️ **ADR 0091(2026-08-05)**:能力面不再是一根轴 —— 认证是**唯一**的权限边界,
> 通过即全能力。hand/orchestrator 双面与座舱 partner 分级已退役。
> **User/Principal 这根轴只管数据归属,不再管能力。**

**不变式:**
- 一个资源恰好一个 owner,**所有权永不共享**;共享的只是可见性。
- **认不出身份 = 匿名,不是创始人。** 任何"兜底成 founder"的默认都是灾难。
- `X-OC-Principal` 只由可信边界注入,**入口必剥**(`cockpit/gateway/src/proxy.ts` 的 STRIP)。
- 锚(`.oc/project`)**不带用户**:用户来自 token,项目来自锚。
- 逐请求身份用 **contextvars**,**绝不改 `os.environ`**(那是进程全局的 = 并发串号)。

设计见 [`docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md`](docs/briefs/user-dimension-account-and-onboarding-spec-and-plan.md),
实施与实际落地见 [`docs/briefs/user-dimension-implementation-plan.md`](docs/briefs/user-dimension-implementation-plan.md)。


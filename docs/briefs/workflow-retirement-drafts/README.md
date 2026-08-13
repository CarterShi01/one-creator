# workflow 退役 · SKILL.md 草稿(待创始人逐条 ack)

> **这些不是真相源。** 真相源是 `team/core/skills/`,写进去要过 `learn-skill.py` 的 P6 闸。
> 本目录只放**待审的草稿**,让 ack 有具体内容可审,而不是盲批。
> **全部落地后整个目录删除。**
>
> 逐条清单与三类动作见 [`../workflow-retirement-migration-worklist.md`](../workflow-retirement-migration-worklist.md)。

## 目录内容

| 草稿 | 对应 | 类 | 落地方式 |
|---|---|---|---|
| `notebook-gardening.md` | A1 | A | **覆盖**已有的 `team/core/skills/notebook-gardening.md` |
| `learning-reflux-distillation.md` | B1 | B | **新建**,走 `learn-skill.py` |

## A1 改了什么

已有 skill 的正文假设执行环境是**容器内挂载的 `/notebook`**,而现实早已变成
**Runner 交付的项目 worktree**。这不是新增能力,是**修正一处真的过时了的描述**。

逐处:

| 位置 | 原 | 改 |
|---|---|---|
| frontmatter `description` | "扫 /notebook" | "扫当前 Notebook 项目 worktree" |
| 开头引言 | "你巡检的是 `/notebook`(容器内挂载)" | "Runner 交给你的当前 Notebook 项目 worktree" |
| 新增**铁律二** | — | 一切路径相对 worktree 根;严禁用绝对 `/notebook` 绕过 |
| "怎么巡"小节标题 | "(在容器内,/notebook 已挂载)" | "(在 Runner 给的 worktree 根内)" |
| 第 1 条命令块 | `cd /notebook` | 删掉,改为先 cd 到 worktree 根、全用相对路径 |
| 产出落点 | `/notebook/.meta/gardener/report-YYYY-MM-DD.md` | `.meta/gardener/report-<当天 YYYY-MM-DD>.md`(相对) |
| 边界【不做】 | "不动 /notebook 之外的东西" | "不写 worktree 之外的东西 · 不用绝对 `/notebook` 路径" |
| `version` | 1.0.0 | 1.1.0 |

逐条清单里还有一条 **A2 `notebook-synthesis`**,与 A1 完全同构(同一处过时描述、同一条补丁),
等 A1 验证无摩擦后照做,草稿届时补上。

## B1 是什么

`oc-reflux-reflect-weekly` 的迁移。它本质是**自动化版的 `/learn`**:
把按职责归并的一周学习摘要炼成至多一条 `skill_candidate` draft。

写成 skill 时强化了两点原 prompt 里已有、但值得写死的纪律:
- **默认答案是"没有"** —— 空手回去是正常出口,硬凑一条才是失败;
- **判据一句话**:"下次遇到同类活儿,这条会不会改变我的做法?"答不上来就不要。

单角色,**不写编排块**(照 `orchestration-schema.md` 的第一条判据)。

## ack 后怎么落地

```bash
# A1:直接覆盖(不新增 catalog 条目,不走 learn-skill.py)
cp docs/briefs/workflow-retirement-drafts/notebook-gardening.md team/core/skills/

# B1:走后端,闸要求原话含 name
python3 brain-mcp/offline/sourcing/learn-skill.py \
  --name learning-reflux-distillation \
  --content-file docs/briefs/workflow-retirement-drafts/learning-reflux-distillation.md \
  --desc "学习回流提炼:把一周学习摘要炼成至多一条 skill_candidate draft,只写人审队列" \
  --division meta --project '*' \
  --from session --ack learning-reflux-distillation \
  --ack-quote "<创始人原话,须逐字包含 learning-reflux-distillation>"
```

两条都落地后跑 `bash team/materialize/install/install-team.sh` 分发。

# OC 手命令 spec(command-spec 单一源,#6)

本目录的 `*.md` 是 OC 手命令的**单一真相源**(`/team` `/work` `/learn`)。projector
`team/scripts/project.sh cc --apply` 按每个 spec 的 frontmatter `surfaces:` 把它**物化进各只手**。

## per-hand 物化(一份源 → N 只手)

| `surfaces:` 含 | 物化到 | 状态 |
|---|---|---|
| `cc` | `~/.claude/commands/<name>.md`(CC slash 命令) | 现行 |
| `codex` | Codex 命令(`project.sh codex` 将来接同一份 spec) | 预留(第二只手) |

frontmatter 缺 `surfaces` = 缺省 `[cc]`。**加命令 = 放个 .md(声明 surfaces),不改 projector。**

## ⚠️ 绝不物化进 Hermes —— 这些动词在 Hermes 是【原生】

这三个命令是**外部手够到 Hermes 原生能力的假肢**(见 `docs/design/interaction-alignment.md` §4),**不对称**:

| 命令 | Hermes 那边对应的(原生) | 所以 |
|---|---|---|
| `/team` | 跟 orchestrator profile 对话本身就是拆+派 | Hermes 不需要 /team skill |
| `/work` | dispatcher 自动派 native worker(push) | Hermes 不需要 /work skill |
| `/learn` | Hermes 原生学习闭环(直接写自己记忆) | reflux 纯手侧,Hermes 不需要 |

**三处一致焊在哪**:不是"把命令物化进 Hermes",而是 **命令底层都打 brain-mcp,而 brain-mcp 薄复用原生**
(`team_surface` = 原生 `_SYSTEM_PROMPT`;`work_signal`/`team_commit` reuse 原生 `kanban_decompose`)。
CI `brain-mcp/selftest_routing.py` 守这个不变量(漂了即红)。Hermes chat = Hermes CLI(同脑),一致免费。

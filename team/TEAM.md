# TEAM — monge-ai 核心团队(★生成★,勿手编;改 profiles/<role>/ 后跑 scripts/gen-team.sh)

| 角色 | 什么事交给它 | model | skills | tools/MCP | 手(workmode) | can-spawn |
|---|---|---|---|---|---|---|
| cto | decompose / route / escalate / founder report (never executes) | tc-code | devops/kanban-orchestrator | hermes-cli, kanban, memory | — | orchestrator |
| dev | pick ticket → writing-plans (if design-heavy) → delegate CC/Codex → PR | tc-code | software-development, autonomous-ai-agents, writing-plans | hermes-cli, terminal, file, code_execution | claude-code | leaf |
| mongolist | traditional-Mongolian encoding/shaping/transliteration review; blocks on regressions | tc-code | software-development | hermes-cli, terminal, file | claude-code | leaf |
| qa | tests / regression / closed-loop smoke / correctness checks | tc-code | dogfood, software-development | hermes-cli, terminal, file, mcp:playwright | claude-code | leaf |

> 能力真相源 = `profiles/<role>/`(SOUL+config.overrides.yaml+skills+agent-card.json)。
> 路由(什么事→谁 + 交接顺序)= `routing.md`。安装到运行时:`scripts/install-team.sh`(team/→hermes-home,单向)。

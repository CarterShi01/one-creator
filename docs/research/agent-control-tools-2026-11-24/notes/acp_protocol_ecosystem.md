# ACP (Agent Client Protocol) and the client-to-coding-agent protocol layer — state as of November 2026

> ⚠️ 历史调研档：这是 2026-11-24 的生态事实快照，不是现行架构或产品能力权威；现状以 `docs/design/` 和当前源码为准。

Research date: 2026-11-24. "ACP" below always means Zed's **Agent Client Protocol** (agentclientprotocol.com) unless explicitly written as "IBM ACP".

Evidence labels used in these notes:
- **[read]** — I fetched the primary page and the claim is from its content.
- **[snippet]** — the claim comes from a search-result summary only; the page itself was not opened. Treat as a lead, not a confirmed fact.

Name-collision warning (applies to every section): IBM/BeeAI's "Agent Communication Protocol" is, in the ACP project's own words, "not related to the Agent Client Protocol"; it was a messaging protocol from IBM's BeeAI project, it merged into A2A under the Linux Foundation, and its repository was archived in August 2025. Articles that mention ACP alongside BeeAI, IBM or agent messaging usually mean that one. — [ACP and other protocols](https://agentclientprotocol.com/get-started/related-protocols.md) [read]; IBM's own page says ACP "is now part of A2A under the Linux Foundation" — [IBM](https://www.ibm.com/think/topics/agent-communication-protocol) [snippet]

---

## 1. ACP status in November 2026: governance, version, transports, main concepts

### Takeaway
ACP is a JSON-RPC 2.0 protocol modelled on LSP, jointly governed by Zed and JetBrains (foundation move announced as a goal, no date). **v1 is the stable version; v2 went Draft on 2026-07-20 and Preview on 2026-11-20.** The only transport defined in the spec is **stdio**; the Streamable HTTP + WebSocket remote transport is still an active RFD, and the v2 Preview explicitly does not include remote transports or prompt steering/queueing.

### Cited Findings

**Governance**
- ACP is jointly governed by Zed and JetBrains under an interim model "while working toward transitioning to an independent foundation"; no timeline or structure is given. — [Governance](https://agentclientprotocol.com/community/governance.md) [read]
- Lead Maintainers (also called BDFL) are Ben Brandt (Zed Industries) and Sergey Ignatov (JetBrains); they "can veto any decision by core maintainers or maintainers". Core maintainers meet every two weeks; smaller proposals go through the RFD process or Zulip. — [Governance](https://agentclientprotocol.com/community/governance.md) [read]
- Sergey Ignatov (JetBrains) joined as Lead Maintainer on 2026-02-04. — [Updates](https://agentclientprotocol.com/updates.md) [read]
- Changes go through "Requests for Dialog" (RFDs); the doc index lists roughly 60 RFDs, including a whole v2 family. — [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]

**Version and release timeline** (all from [Updates](https://agentclientprotocol.com/updates.md) [read])
- 2025-10-24: session config options stabilised (models, modes, reasoning levels as session settings); `clientInfo`/`agentInfo` added.
- 2026-02-18: `session/list` stabilised.
- 2026-03-09: ACP Registry released; session info updates (e.g. titles pushed by the agent) stabilised.
- 2026-04-22: `session/resume` (reconnect without replaying history) and `session/close` stabilised; Transports Working Group formed.
- 2026-04-23: `logout` stabilised.
- 2026-05-21: `additionalDirectories` (extra workspace roots) stabilised.
- 2026-06-01: `session/delete`; 2026-06-05: message IDs and `usage_update` (context use and optional cumulative cost).
- 2026-06-25: Rust and TypeScript SDKs reach 1.0.0.
- 2026-06-29: `$/cancel_request`; 2026-07-06: boolean config options.
- 2026-07-20: **ACP v2 Draft** published; 2026-07-22: elicitation (structured form and URL-mode user input) stabilised.
- 2026-08-20: terminal authentication stabilised.
- 2026-09-17: tool call names; 2026-10-09: session notices and session compaction; 2026-11-06: client-provided system prompt.
- 2026-11-20: **ACP v2 Preview**; subagent sessions and plan operations stabilised.

**What v2 Preview is** (from [ACP v2 is available in Preview](https://agentclientprotocol.com/announcements/acp-v2-preview.md) [read])
- The design is described as "settled enough to build on" but v2 is not frozen; no date for stable is given.
- v1 remains necessary; agents can serve v2 to any client that asks and version negotiation decides per connection. Rust and TypeScript SDKs include routers that send each connection to a v1 or v2 implementation.
- **Not in this Preview: remote transports and steering/queueing of prompts.**
- Prompt lifecycle: `session/prompt` returns a `messageId`; an agent cannot reject a prompt only because it is busy; retries carry an `idempotencyKey`.
- Background work: state updates carry a `background` list of running terminals, tool calls and subagents; tool calls can be `paused`; individual items can be cancelled with `tool_call/cancel` / `terminal/cancel`.
- Subagents are baseline in v2 (child sessions, every client must handle them).
- Reconnection: `replay_complete` marks the end of history replay after `session/resume`; retry classes say which methods are safe to resend.
- SDK status: Rust behind `unstable_protocol_v2`; TypeScript under `@agentclientprotocol/sdk/experimental/v2`; Kotlin and Python have v2 APIs being updated. The Claude and Codex adapters serve v2 alongside v1.

**Transports**
- "The protocol currently defines one transport mechanism for agent-client communication" — stdio; "Agents and clients SHOULD support stdio whenever possible"; "A remote transport based on Streamable HTTP is being specified in the transport RFD"; custom transports MAY be implemented. — [Transports](https://agentclientprotocol.com/protocol/transports) [read]
- The Transports Working Group (formed 2026-04-22) is led by Anna Zhdan (JetBrains) and Alex Hancock (Block / Goose). — [Transports WG announcement](https://agentclientprotocol.com/announcements/transports-working-group.md) [snippet], [Updates](https://agentclientprotocol.com/updates.md) [read]
- The remote-transport RFD (authors alexhancock, jh-block; champion anna239) is in "Active" state; Goose reference implementation "in progress". Design: single `/acp` endpoint; Streamable HTTP profile (requires HTTP/2; POST for client→server, long-lived GET SSE streams per connection and per session, DELETE to end); WebSocket profile via upgrade (clients must support WebSocket; servers may offer only WebSocket); `Acp-Connection-Id` and `Acp-Session-Id` headers; clients must keep cookies (sticky sessions); authentication is "orthogonal and layered on top via HTTP headers", query parameters or WebSocket subprotocols. — [Streamable HTTP & WebSocket Transport RFD](https://agentclientprotocol.com/rfds/streamable-http-websocket-transport.md) [read]
- Reconnection in that RFD for v1 is the implementer's responsibility: sessions persist server-side, client reconnects and calls `session/load`; there is no message sequencing or replay, so messages sent during a disconnect are lost. `Last-Event-ID`-style resumption and keepalive are deferred to v2. — [same RFD](https://agentclientprotocol.com/rfds/streamable-http-websocket-transport.md) [read]
- Individual agents already ship non-standard remote options: GitHub Copilot CLI's ACP server takes `--stdio` or `--port` (TCP mode, e.g. `copilot --acp --port 3000`). — [GitHub Docs: ACP server](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) [snippet]

**Main concepts (v1 doc pages that exist)** — [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]
- Initialization (capability negotiation), Authentication, Session Setup, Session List, Session Delete, Prompt Turn, Content, Tool Calls, Agent Plan, Elicitation, File System, Terminals, Session Config Options, Session Modes, Slash Commands, Subagents, Transports, Request Cancellation, Errors, Extensibility, Security.
- The v2 doc set has no separate "File System", "Terminals" or "Session Modes" pages; there is an RFD titled "v2 Client Filesystem and Terminal Execution Surface" and another "v2 Permission Requests". — [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]
- The v2 background-work RFD states that v1 terminals are client-owned, and in v2 terminals represent backgrounded processes that stay live until they report an `exitStatus`. — [v2 Background Work RFD](https://agentclientprotocol.com/rfds/v2/background-work.md) [read]
- MCP pass-through: the client passes MCP servers to the agent in `session/new`; a client can expose its own tools as an MCP server; ACP reuses MCP's content-block JSON and adds coding types (diffs, plans, permission requests). An RFD proposes carrying MCP over the existing ACP connection ("MCP-over-ACP"). — [ACP and other protocols](https://agentclientprotocol.com/get-started/related-protocols.md) [read]
- Permission requests in practice: Cursor's ACP server sends `session/request_permission` and the client answers `allow-once`, `allow-always` or `reject-once`; if the client does not answer, tool execution can block. Modes there are `agent`, `plan`, `ask`. — [Cursor CLI ACP docs](https://cursor.com/docs/cli/acp) [read]
- Extensibility is used heavily by vendors: Cursor adds `cursor/ask_question`, `cursor/create_plan`, `cursor/update_todos`, `cursor/task`, `cursor/generate_image`. — [Cursor CLI ACP docs](https://cursor.com/docs/cli/acp) [read]
- Still-open RFDs relevant to a hub (not stabilised as of the index): session fork, session status, client-set session titles, session archive, session cursors, prompt suggestions, agent skills, configurable LLM providers, agent authentication state query, proxy chains, end-turn token usage. — [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]

### Inferences
- For a hub, "ACP today" effectively means **v1 over stdio, launched as a local subprocess**. Anything remote is either a vendor-specific extra (Copilot TCP port) or the hub's own tunnel carrying stdio JSON-RPC.
- The absence of v2 File System / Terminals / Session Modes pages suggests v2 moves file and terminal execution to the agent side and folds modes into config options; I did not read those RFDs, so this is an inference from the doc index and the background-work RFD only.
- The pace (about 25 stabilisations in 2026, v2 Preview four days before this research) means the protocol is actively moving; a hub should pin SDK versions and expect to support v1 and v2 side by side.

### Gaps
- No date for v2 stable or for the foundation move was found.
- I did not read the individual v1 pages for session modes, slash commands, file system and terminals; their details above are limited to what the index and neighbouring pages state.
- Whether any SDK already ships the Streamable HTTP/WebSocket transport as a supported feature was not confirmed (the RFD says Rust and TypeScript clients are planned after the Goose reference implementation).

---

## 2. Who speaks ACP: agents, clients, registry

### Takeaway
By November 2026 the official lists name about 50 agents and well over 150 clients; nearly every mainstream coding CLI has an ACP mode, with Claude and Codex being the two notable ones that go through an adapter. The official registry (46 entries) gives clients a JSON catalogue with npx/uvx/binary launch recipes, which is what "one-click install" amounts to.

### Support matrix — agents

"Listed" = appears on the official [Agents page](https://agentclientprotocol.com/get-started/agents) [read]. "Registry" = appears in the official [Registry list](https://agentclientprotocol.com/get-started/registry.md) [read]. The Agents page only marks four entries as "via adapter"; everything else is unmarked, which I report as "native (unmarked)".

| Agent | ACP route | Listed | Registry | Notes and source |
|---|---|---|---|---|
| Claude Code / Claude Agent | **Adapter**: `zed-industries/claude-agent-acp` on the Claude Agent SDK | Yes (as "Claude Agent") | Yes | "Use Claude Agent SDK from any ACP client"; v2 agent "runs straight on Claude Code instead of translating to v1"; about 2.8k stars — [repo](https://github.com/zed-industries/claude-agent-acp) [read] |
| Codex CLI | **Adapter**: `agentclientprotocol/codex-acp` (now under the ACP org) | Yes | Yes | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| Gemini CLI | Native (unmarked) | Yes | Yes | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| OpenCode | Native (unmarked) | Yes | Yes ("OpenCode" and "OpenCode V2") | [Registry](https://agentclientprotocol.com/get-started/registry.md) [read] |
| Goose (Block) | Native (unmarked) | Yes | Yes | Block also co-leads the transport WG — [Updates](https://agentclientprotocol.com/updates.md) [read] |
| Cursor CLI | Native: `agent acp` subcommand, stdio | Yes | Yes | [Cursor docs](https://cursor.com/docs/cli/acp) [read] |
| GitHub Copilot CLI | Native: `copilot --acp` (stdio default, or `--port`); **public preview** since 2026-01-28 | Yes | Yes | [GitHub Docs](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) [snippet]; [changelog](https://github.blog/changelog/2026-01-28-acp-support-in-copilot-cli-is-now-in-public-preview/) [snippet] |
| Qwen Code | Native (unmarked) | Yes | Yes | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| Kimi (Moonshot) | Native (unmarked) | Yes (Kimi CLI) | Yes: "Kimi Code" plus "Kimi CLI (Legacy), archived" | [Registry](https://agentclientprotocol.com/get-started/registry.md) [read] |
| Amp | Not determined | No | Yes | Only the registry entry was seen — [Registry](https://agentclientprotocol.com/get-started/registry.md) [read] |
| Hermes Agent (Nous Research) | Native (unmarked) | Yes | No | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| OpenClaw | Native (unmarked); also listed as a connector on the Clients page | Yes | No | [Agents page](https://agentclientprotocol.com/get-started/agents), [Clients page](https://agentclientprotocol.com/get-started/clients) [read] |
| Pi | **Adapter**: `svkozak/pi-acp` | Yes | Yes ("pi ACP") | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| Junie (JetBrains) | Native (unmarked) | Yes | Yes | [Agents page](https://agentclientprotocol.com/get-started/agents) [read] |
| Kiro CLI (AWS) | Native (unmarked) | Yes | Yes | same |
| Cline | Native (unmarked) | Yes | Yes | same |
| Factory Droid | Native (unmarked) | Yes | Yes | same |
| Augment (Auggie CLI) | Native (unmarked) | Yes | Yes | same |
| Mistral Vibe | Native (unmarked) | Yes | Yes | same |
| Qoder CLI | Native (unmarked) | Yes | Yes | same |
| OpenHands | Native (unmarked) | Yes | No | same |
| Grok Build | Native (unmarked) | Yes | Yes | same |
| Devin, Google Antigravity, Kilo, Codebuddy Code, MiniMax Code, GLM Agent, Poolside, Stakpak, DeepAgents and others | Not determined | Mixed | Yes | [Registry](https://agentclientprotocol.com/get-started/registry.md) [read] |

### Support matrix — clients

All from the official [Clients page](https://agentclientprotocol.com/get-started/clients) [read] unless noted.

| Category | Clients named |
|---|---|
| Editors / IDEs | Zed; JetBrains IDEs; Neovim (CodeCompanion, agentic.nvim, avante.nvim, hermes.nvim); Emacs (agent-shell.el); Obsidian (Agent Client, Agent Console, Copilot for Obsidian, Obsidian Harness); VS Code only through third-party extensions (ACP Client, ACP Patchbay, Multicoder, Exo, Poolside Assistant); Sublime Text, Qt Creator, Pulsar, Visual Studio (via Poolside), Unity, Zotero |
| CLI / TUI | acpx, Toad, Nori CLI, Orca CLI, Hydra, SpurCode, acp-runner |
| Desktop / web hubs | AionUi, DeepChat, Devin Desktop, Kepler (GitKraken), Tidewave, Codeg, Jockey, Tesseract ("desktop app for 14 agents"), Harnss, Open Walnut, Olympus Coder, VibeAround, Happier and about 70 more |
| Mobile | Happy (iOS, Android, Web), Agmente (iOS), AgentDeck, Ferngeist, Mobvibe, Mobaide, Orca Mobile, Shellular, Runmote, TermFold, VACP, acpantenna |
| Messaging bridges | Telegram, Discord, Slack, WeChat, QQ, Lark/Feishu, DingTalk, WeCom, LINE, Matrix, Teams, Mattermost (OpenACP, cc-connect, Lark ACP, WeChat ACP, Switch and others) |
| Notebooks / data | Jupyter (agent-client-kernel), marimo, DuckDB extension |

### Cited Findings
- JetBrains began shipping ACP support as a beta in IDE release candidates in December 2025; JetBrains AI Assistant help (2026.2 / 2026.3) documents connecting external ACP agents to AI Chat, and one version notes ACP agents can be connected without a JetBrains AI subscription. — [JetBrains blog, Dec 2025](https://blog.jetbrains.com/ai/2025/12/bring-your-own-ai-agent-to-jetbrains-ides/) [snippet]; [AI Assistant help](https://www.jetbrains.com/help/ai-assistant/2026.2/acp.html) [snippet]
- JetBrains announced the ACP agent registry in January 2026. — [JetBrains blog](https://blog.jetbrains.com/ai/2026/01/acp-agent-registry/) [snippet]. The ACP site dates the registry's stabilisation/release to 2026-03-09. — [Updates](https://agentclientprotocol.com/updates.md) [read]
- VS Code has no first-party ACP client; all VS Code entries on the Clients page are third-party extensions. — [Clients page](https://agentclientprotocol.com/get-started/clients) [read]. One 2026 overview attributes to Microsoft the position that not everything an agent SDK offers is available via ACP, so it prefers agent-specific integrations. — search summary of [stepto.net overview](https://stepto.net/blog/agent-client-protocol-bring-your-own-agent-ide-2026) / [ustechautomations overview](https://ustechautomations.com/resources/blog/agent-client-protocol-explained-what-it-changes) [snippet; which of the two says it was not verified, and neither is a primary source]

**Registry mechanics**
- The registry is a curated set with source at `github.com/agentclientprotocol/registry`; clients fetch `https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json`. Each agent has `<id>/agent.json` plus optional `icon.svg`. — [ACP Registry](https://agentclientprotocol.com/get-started/registry.md) [read]
- `agent.json` required fields: `id`, `name`, `version` (semver), `description`, `distribution`; optional `repository`, `authors`, `license`, `icon` (16×16 monochrome SVG using `currentColor`). — [Registry RFD](https://agentclientprotocol.com/rfds/acp-agent-registry.md) [read]
- Three distribution strategies, one or more per agent: `binary` (per `<os>-<arch>` archive URL plus `cmd`, `args`, `env`; all three operating systems required — "CI will reject entries that only cover a subset"), `npx` (package plus args/env), `uvx` (same). — [Registry RFD](https://agentclientprotocol.com/rfds/acp-agent-registry.md) [read]
- Listing requirement: the agent must support **Agent Auth** (agent runs its own OAuth flow, opens the browser, runs a local callback server) or **Terminal Auth** (interactive terminal setup launched with extra args/env); CI checks that `initialize` returns a non-empty `authMethods`. — [Registry RFD](https://agentclientprotocol.com/rfds/acp-agent-registry.md) [read]
- Version upkeep: an hourly workflow checks npm, PyPI and GitHub releases and opens PRs; pushes to `main` rebuild `registry.json`. — [Registry RFD](https://agentclientprotocol.com/rfds/acp-agent-registry.md) [read] (the RFD describes this as the planned workflow)

### Inferences
- "One-click install" is not an installer protocol: the client reads `registry.json`, then either runs `npx <package>` / `uvx <package>` or downloads and unpacks a platform archive and runs `cmd`. The client therefore needs Node or uv on the machine for many agents, or must bundle them. The docs do not describe the client-side install flow in more detail than this.
- Claude and Codex — the two most-used agents — are reached through adapters maintained by Zed and the ACP org rather than by Anthropic/OpenAI, so feature parity for those two depends on adapter maintainers tracking the vendors' own SDK/app-server.
- The long tail of clients (messaging bridges, mobile apps, "run N agents in worktrees" desktops) shows ACP is already used well beyond editors, including by hub-style products.

### Gaps
- Amp: only its registry entry was seen; whether it is native or an adapter, and who maintains it, was not confirmed.
- I did not open the individual vendor docs for Gemini CLI, OpenCode, Goose, Qwen Code, Kimi, Hermes or OpenClaw; "native (unmarked)" rests on the official Agents page not marking them as adapters.
- Which clients actually consume the registry (beyond Zed and JetBrains, implied by the JetBrains blog and a Zed page saying Junie "can be installed from the ACP Registry" — [zed.dev](https://zed.dev/acp/agent/junie) [snippet]) is not listed anywhere I found.
- No usage or download numbers for ACP agents/clients were found.

---

## 3. Authentication when a client launches an agent over ACP

### Takeaway
ACP does not carry credentials; the agent owns its login. The client's job is to show the agent's advertised `authMethods` and either call `authenticate` (agent runs its own OAuth/browser flow) or open a terminal running the agent's login command. In practice agents reuse whatever login the CLI already has on the machine, but the spec does not promise that.

### Cited Findings
- Agents list `authMethods` in `initialize`. Type `agent` (default): the agent handles login itself and the client calls `authenticate` with the method `id`. Type `terminal`: the client runs the agent program interactively with the given `args`/`env`, "presents the terminal to the user and waits for the process to exit"; exit 0 = success, after which the client reconnects and re-initialises. Terminal methods need `clientCapabilities.auth.terminal: true`. — [Authentication (v1)](https://agentclientprotocol.com/protocol/v1/authentication.md) [read]
- Guidance: clients "SHOULD show the appended `args` and `env` before launch"; `env` values "SHOULD NOT contain secrets"; agents "SHOULD provide arguments that enter a login-only flow and exit when it completes". — [Authentication (v1)](https://agentclientprotocol.com/protocol/v1/authentication.md) [read]
- Gated requests fail with `auth_required` until authentication succeeds. `logout` exists only if the agent advertises `agentCapabilities.auth.logout`; what happens to running sessions after logout is left to the agent. — [Authentication (v1)](https://agentclientprotocol.com/protocol/v1/authentication.md) [read]
- Terminal authentication was stabilised 2026-08-20; `logout` on 2026-04-23. — [Updates](https://agentclientprotocol.com/updates.md) [read]
- The spec page does not say whether an agent with a stored login skips the flow. — [Authentication (v1)](https://agentclientprotocol.com/protocol/v1/authentication.md) [read]
- An RFD "Agent Authentication State Query" (`get-auth-state`) is listed but not among stabilised features. — [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]
- Cursor: the ACP server advertises `cursor_login`; you can pre-authenticate through an existing login (`agent login`), an API key (`--api-key` / `CURSOR_API_KEY`) or an auth token (`--auth-token` / `CURSOR_AUTH_TOKEN`). — [Cursor CLI ACP docs](https://cursor.com/docs/cli/acp) [read]
- Copilot CLI: the documented client example requires "an installed and authenticated Copilot CLI"; some language versions of the page say bring-your-own-key sessions can run in ACP mode without a GitHub login. — [GitHub Docs](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) [snippet; the BYOK detail was not seen on the English page]
- Claude adapter: the README does not state how auth works; it only mentions that a full binary smoke test "needs a Claude login". — [claude-agent-acp](https://github.com/zed-industries/claude-agent-acp) [read]
- For comparison, Codex app-server makes login a first-class client-driven flow: `account/login/start`, `account/login/completed` notification, modes `apikey`, `chatgpt` (browser or device-code), experimental `chatgptAuthTokens`, and Bedrock. — [Codex App Server docs](https://learn.chatgpt.com/docs/app-server.md) [read]

### Inferences
- The realistic "sign in to this agent" UI for a hub is: (1) start the agent, (2) try `session/new`, (3) on `auth_required` show a button per `authMethods` entry, (4) for `agent` type call `authenticate` and let the agent open the browser, for `terminal` type show an embedded terminal running the login command. Because the agent is a local process running as the user, an existing CLI login is normally picked up (confirmed for Cursor, implied for Copilot), so most users see no prompt at all.
- The lack of a stabilised "am I logged in / as whom" query means a hub cannot reliably show account identity or login state per agent through ACP alone today.
- Agent-run OAuth with a local callback server assumes the browser and the agent are on the same machine; this breaks down for an agent on a remote host, which is presumably why terminal auth and the auth-state RFD exist.

### Gaps
- Whether `claude-agent-acp` and `codex-acp` reuse the Claude Code / Codex CLI logins, and which `authMethods` they advertise, was not confirmed from their documentation.
- An `env_var`-style auth method type was not found in the v1 authentication page; the v2 authentication page was not read.

---

## 4. Known gaps and complaints

### Takeaway
The gaps that matter for a hub are structural rather than cosmetic: no standard remote transport yet, no model for an agent that keeps working or reaches the user when no client is attached, steering/queueing still missing from v2 Preview, and vendor-specific features (billing/limits, vendor UI methods) living outside the standard. First-hand, well-sourced complaint write-ups were sparse in this search.

### Cited Findings
- Remote: stdio is the only defined transport; the remote RFD is still active, and v2 Preview excludes remote transports. — [Transports](https://agentclientprotocol.com/protocol/transports), [v2 Preview](https://agentclientprotocol.com/announcements/acp-v2-preview.md) [read]
- Reconnect loss: under the remote RFD's v1 rules there is no sequencing or replay; messages sent during a disconnect are lost. — [Transport RFD](https://agentclientprotocol.com/rfds/streamable-http-websocket-transport.md) [read]
- Steering/queueing of prompts is not in v2 Preview; the Claude adapter notes "Steering is v1 only". — [v2 Preview](https://agentclientprotocol.com/announcements/acp-v2-preview.md), [claude-agent-acp](https://github.com/zed-industries/claude-agent-acp) [read]
- Background work, as described by ACP's own RFD: a session reporting `idle` says nothing about background processes; stale `pending`/`in_progress` tool calls are common and clients wrongly mark them finished; `session/cancel` does not reliably stop background work; closing and resuming lose the record of what is running; "adapters work around this with private extensions that only one Client understands"; v1 has no equivalent. — [v2 Background Work RFD](https://agentclientprotocol.com/rfds/v2/background-work.md) [read]
- Explicitly out of scope even in v2 background work: "work that outlives the session, such as a durable cron job saved in a project, or a cloud-hosted agent"; terminal input/resize; client-initiated pause/resume; scheduled-run times; whether finished background work will start a new turn. — [v2 Background Work RFD](https://agentclientprotocol.com/rfds/v2/background-work.md) [read]
- Vendor feature lag / non-portability: Cursor notes team-level MCP servers from its dashboard are not supported in ACP mode, says ACP "is intended for building custom clients and integrations", and exposes several `cursor/*` extension methods a generic client will not understand. — [Cursor CLI ACP docs](https://cursor.com/docs/cli/acp) [read]
- Adapter quirks: on v2, stdio MCP server commands must be absolute paths (relative ones like `npx` fail with `-32602`); v1 clients get no session cursors. — [claude-agent-acp](https://github.com/zed-industries/claude-agent-acp) [read]
- Preview status of big-vendor support: Copilot CLI's ACP server is "in public preview and subject to change". — [GitHub Docs](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) [snippet]
- One hub-style project (a session-contract issue dated 2026-11-21) evaluated ACP v2 and "concluded against" using ACP as the wrapper for Claude Code and Codex, choosing to borrow shapes (the `background` snapshot) "without a dependency on the protocol or its SDK". The issue itself does not state the reasons. — [usine issue #1378](https://github.com/basaltbytes/usine/issues/1378) [read]. A search summary of the same issue claimed the reasons were missing fields for plan rate-limit windows, usage-credit signals and tokens by billing rate; **this was not confirmed when the page was read**, so treat it as unverified.
- Multi-session: `session/list`, `session/resume`, `session/close`, `session/delete` only became stable between February and June 2026; fork, status, archive and cursors are still RFDs. — [Updates](https://agentclientprotocol.com/updates.md), [llms.txt index](https://agentclientprotocol.com/llms.txt) [read]

### Inferences
- **Client-gone case is unaddressed.** ACP is a client-driven session protocol: the agent only talks on a connection a client opened. There is no notion of the agent pushing a notification to an absent client, registering itself with a hub, or being woken by an external event. Combined with the "work that outlives the session" exclusion, a hub that wants always-on agents must supply that layer itself (keep the agent process and connection alive on the hub side, and do its own notification).
- A permission request with no client attached simply blocks (Cursor states this), so unattended runs need either permissive modes or a hub-side auto-responder.
- Feature lag is inherent in the adapter route for Claude and Codex: every new native feature needs adapter work, and v2 parity is still catching up (steering).
- Usage/billing/limit telemetry is thin in the standard (`usage_update` gives context use and optional cumulative cost); anything about subscription limits is vendor-specific.

### Gaps
- I found no substantial first-hand post-mortem from a team that shipped a multi-agent client on ACP and described its pain points; the complaint evidence above is mostly ACP's own RFD problem statements plus one project issue.
- No reliable source was found on ACP performance or stability problems at scale (many concurrent sessions per agent process).
- Whether ACP agents commonly support several concurrent sessions in one process (versus one process per session) was not confirmed.

---

## 5. Alternatives and neighbours

### Takeaway
Each vendor still has a richer native control surface than its ACP face (Codex app-server, Claude Agent SDK / stream-json / Remote Control, OpenCode's HTTP server). ACP is the only one that spans vendors for "start and steer a session"; none of the session protocols, ACP included, covers "an always-on agent connects in to a hub" — that role is filled by MCP in the pull direction, A2A, or vendor relays.

### Comparison table

| Option | What it is | Good at | Who uses it | (a) Hub starts and steers sessions | (b) Always-on agent connects in |
|---|---|---|---|---|---|
| **ACP v1 (stdio)** | Vendor-neutral JSON-RPC session protocol | One integration for ~50 agents; permissions, plans, diffs, MCP pass-through, registry | Zed, JetBrains, 150+ listed clients | Yes, for a local subprocess; remote is non-standard | No — client always initiates; no absent-client model |
| **Codex app-server** | Codex's own JSON-RPC protocol and long-lived process | Full Codex surface: threads/turns/items, `turn/steer`, fork, list, approvals, client-driven login | Codex CLI, VS Code extension, some orchestrators | Yes, Codex only; richest for Codex | No inbound registration; WebSocket listener is "experimental and unsupported" |
| **Claude Agent SDK / `claude -p` stream-json** | Library and headless CLI mode driving Claude Code | Full Claude Code surface, bidirectional streaming, permission callback | SDK-based apps; the ACP adapter itself is built on it | Yes, Claude only | No |
| **Claude Code Remote Control** | Vendor relay: local session registers outbound with Anthropic and is driven from claude.ai / mobile | Zero-config remote, survives sleep/network drops, server mode with up to 32 sessions | Anthropic's own web/mobile/desktop clients | Not for third parties — clients are Anthropic's | Yes in shape (outbound register + poll), but only to Anthropic's hub |
| **OpenCode server API** | HTTP + OpenAPI server with event stream, pairing auth | Multi-client attach, queued prompts, rich session ops (fork, move, export/import, inbox, interrupt) | OpenCode's own TUI/web/SDK clients | Yes, OpenCode only; remote-capable by design | Partly — the server is always-on and clients attach, but the hub must still reach the server |
| **A2A** | Agent-to-agent task delegation protocol (Linux Foundation) | Handing a task to an autonomous remote agent; agent cards, discovery | Enterprise agent frameworks | Coarse: tasks, not interactive turns with permission prompts | Closer fit conceptually (agents as network services), but coding CLIs do not speak it |
| **MCP in the pull direction** | Hub exposes an MCP server; the agent calls hub tools to fetch work and report | Works with every agent that supports MCP; agent keeps its native UI, login and features | Hub products that want any agent to connect in | No direct steering; hub can only answer when the agent calls | Yes — the only universally available route today |
| **AG-UI** | Agent-to-frontend event protocol (CopilotKit) | Embedding agent UIs in web apps; framework agents | Agent frameworks (cloud vendors per vendor reports) | Not for coding CLIs | No |
| **tmux / PTY wrapping** | Run the real CLI in a pseudo-terminal and send keys / read screen | 100% native feature parity, works with any CLI on day one | Many parallel-runner tools (Claude Squad, dmux, etc.) | Yes but fragile: no typed events, screen-scraping | Agent process can be long-lived; no structured connection |

### Cited Findings

**Codex app-server**
- It is "the interface the Codex CLI and rich clients such as the VS Code extension use"; for CI/job automation the docs recommend the Codex SDK instead. — [Codex App Server docs](https://learn.chatgpt.com/docs/app-server.md) [read]
- Transports: stdio (default, JSONL), WebSocket ("experimental and unsupported"; non-loopback listeners allow unauthenticated connections by default during rollout), Unix socket. The CLI can connect to a remote app server with `--remote`; non-local connections need a capability or signed bearer token and TLS. — [same](https://learn.chatgpt.com/docs/app-server.md) [read]
- Model: thread → turns → items; `thread/resume`, `thread/fork`, `thread/list`; `turn/steer` adds input to the active turn; approvals answered with `accept`, `acceptForSession`, `decline`, `cancel`. Many methods need `experimentalApi`; no formal stability guarantee is stated. — [same](https://learn.chatgpt.com/docs/app-server.md) [read]
- The page says app-server auth "has never been permitted for commercial or hosted services". — [same](https://learn.chatgpt.com/docs/app-server.md) [read; the exact scope of this restriction should be re-read before relying on it]
- OpenAI describes the app server as both the JSON-RPC protocol and a long-lived process hosting the Codex core threads, storing event history so clients can reconnect. — [OpenAI: Unlocking the Codex harness](https://openai.com/index/unlocking-the-codex-harness) [snippet]
- InfoQ (February 2026) frames app-server as Codex-specific and ACP as the complementary universal standard, noting Codex CLI is also listed among ACP agents. — [InfoQ](https://www.infoq.com/news/2026/02/opanai-codex-app-server) [snippet]

**Claude Agent SDK / headless / Remote Control**
- Headless bidirectional mode: `claude -p --input-format stream-json --output-format stream-json --verbose`, each stdin message being a user turn; `--include-partial-messages` for token streaming. — [Claude Code headless docs](https://code.claude.com/docs/en/headless) [snippet]
- The ACP adapter for Claude is itself built on the Claude Agent SDK. — [claude-agent-acp](https://github.com/zed-industries/claude-agent-acp) [read]
- Remote Control connects claude.ai/code or the Claude iOS/Android app to a Claude Code session running on the user's machine; execution and filesystem stay local; the computer must stay on and the `claude` process running. — [Remote Control docs](https://code.claude.com/docs/en/remote-control.md) [read]
- Mechanism: "Your local Claude Code session makes outbound HTTPS requests only and never opens inbound ports on your machine. When you start Remote Control, it registers with the Anthropic API and polls for work." Transcripts are stored on Anthropic servers while connected. — [same](https://code.claude.com/docs/en/remote-control.md) [read]
- Requirements and limits: Pro, Max, Ultra, Team, Enterprise plans; "API keys are not supported"; unavailable when `ANTHROPIC_BASE_URL` points elsewhere; server mode (`claude remote-control`) supports `--spawn same-dir|worktree` and `--capacity` (default 32 concurrent sessions); each interactive process registers one remote session. — [same](https://code.claude.com/docs/en/remote-control.md) [read]
- The documented clients are Anthropic's own (claude.ai/code, mobile apps, Desktop, VS Code extension); the page describes no third-party client interface. — [same](https://code.claude.com/docs/en/remote-control.md) [read]
- Reported problems with Claude Code's native background sessions and unattended SDK sessions (e.g. background commands stopped at 30 minutes for `-p`/SDK hosts) exist as GitHub issues. — [claude-code #75037](https://github.com/anthropics/claude-code/issues/75037), [#99965](https://github.com/anthropics/claude-code/issues/99965) [snippet]

**OpenCode server**
- The API reference is generated from an OpenAPI 3.1 document (`/docs/openapi.json`), listing 178 operations; the surface is described as "Experimental HttpApi surface for selected instance routes". — [OpenCode server docs](https://opencode.ai/docs/server/) [read, first 100k characters only]
- Sessions: list with cursor pagination, create/get/update/delete, fork, switch agent or model, move, prompt, command, shell, compact, staged revert, diff, inbox, interrupt, permission and form replies, export/import. Prompts return once queued; clients wait via session events. — [same](https://opencode.ai/docs/server/) [read]
- Auth: `POST /api/pair` creates a short-lived single-use code redeemed at `/auth/connect/{code}`. A client can host an MCP server over WebSocket at `/api/experimental/client-mcp`. — [same](https://opencode.ai/docs/server/) [read]

**A2A**
- ACP's own positioning: "Use ACP when a program drives an Agent and stays involved during each turn." "Use A2A when an agent hands a task to another agent" that then handles it on its own. — [ACP and other protocols](https://agentclientprotocol.com/get-started/related-protocols.md) [read]
- A2A v1.0 shipped in March 2026 (multi-protocol bindings, version negotiation, multi-tenancy, signed agent cards). — search summary citing [AAIF](https://aaif.io/blog/a2a-joins-aaif) and [LF AI & Data](https://lfaidata.foundation/?p=7689) [snippet]
- Foundation home: sources conflict on timing — an AAIF post dated 2026-08-17 says A2A is joining the Agentic AI Foundation as a hosted project, while an academic survey says AAIF was launched in December 2025 hosting MCP, A2A and related infrastructure. — [AAIF](https://aaif.io/blog/a2a-joins-aaif) vs [arXiv 2507.10644](https://arxiv.org/pdf/2507.10644) [snippet; unresolved]

**MCP**
- ACP positions MCP as complementary: MCP connects an agent to tools, ACP connects a client to the agent; "You don't choose between them." — [ACP and other protocols](https://agentclientprotocol.com/get-started/related-protocols.md) [read]

**AG-UI**
- AG-UI is CopilotKit's open protocol for connecting agents to user-facing apps; a May 2026 report says Google, Microsoft, Amazon and Oracle ship native AG-UI support in their agent frameworks. — [beri.net](https://www.beri.net/article/2026-05-07-ag-ui-big-four-cloud-chatbot-ux-over) [snippet; secondary source], [CopilotKit](https://www.copilotkit.ai/blog/ag-ui-is-redefining-the-agent-user-interaction-layer) [snippet; vendor]
- The ACP related-protocols page does not mention AG-UI at all. — [ACP and other protocols](https://agentclientprotocol.com/get-started/related-protocols.md) [read]

**tmux / PTY**
- A Codex-focused analysis argues that driving agents via `tmux send-keys` is fragile — "screen-scraping your own processes" — and proposes ACP (via the `acpx` CLI) as the typed layer for session creation, prompts and cancellation. — [cmux, ACPX, and OMX](https://codex.danielvaughan.com/2026/04/09/cmux-acpx-omx-three-layers-multi-agent-ux/) [snippet]
- tmux remains widely used: roundups list many tmux-based parallel runners (dmux, Claude Squad), and one guide says Claude Code's split-pane Agent Teams mode uses tmux as backend. — [amux roundup](https://amux.io/guides/best-ai-agent-multiplexers-2026/), [tmux article](https://pasqualepillitteri.it/en/news/3493/tmux-runtime-coding-agents-2026) [snippet; secondary sources]

### Inferences
- For goal **(a) start and steer sessions**, ACP gives breadth and the native protocols give depth. A pragmatic design is ACP as the default driver, with optional native drivers for the two or three agents where depth matters (Codex app-server for steer/fork/login; Claude Agent SDK for Claude-specific features), keeping PTY wrapping as the last-resort fallback for agents with no structured interface.
- For goal **(b) always-on agents connect in**, no session protocol helps. Remote Control proves the pattern that works (agent makes outbound connection, registers, polls for work, no inbound ports) but is closed to third-party hubs. The vendor-neutral equivalent available today is the agent pulling from the hub over MCP, because every agent in the matrix supports MCP servers and the agent keeps its own login and features. The trade-off is that the hub cannot push: it can only respond when the agent calls, so some wake mechanism is needed.
- A2A is aimed at autonomous agent services with agent cards; I found no evidence of mainstream coding CLIs exposing themselves as A2A servers, so it is not a practical connector for these agents today.
- AG-UI solves a different problem (agent framework to web UI) and does not overlap with driving coding CLIs.

### Gaps
- MCP "reverse direction" (agent pulls work from a hub) was not researched from primary sources in this pass; the row in the table and the inference rest on the general fact that these agents accept MCP servers (shown by ACP's `session/new` MCP pass-through and Cursor's MCP config), not on a documented pattern or named products.
- The last ~13k characters of the Codex app-server page and ~225k of the OpenCode server page were not read; the OpenCode page did not show how the server is started, an SDK, or the `opencode acp` command.
- Claude Agent SDK documentation itself was not opened; SDK session/resume details are not covered here.
- No source was found that maps ACP session/turn concepts one-to-one onto Codex threads/turns.

---

## 6. Trend: is the ecosystem converging on ACP, and what do hub builders recommend?

### Takeaway
On the "client drives agent" axis the evidence points to convergence on ACP as the common denominator: two IDE vendors govern it, nearly every agent vendor ships an ACP mode or is covered by an adapter, and the client list grew to 150+ including many hub-style products. But it is convergence as a **lowest common layer**, not a replacement for native surfaces, and I found little explicit "what we recommend" writing from hub builders.

### Cited Findings
- Breadth: about 50 agents on the official agents list, 46 in the registry, and a client list spanning IDEs, TUIs, desktop hubs, mobile apps and messaging bridges. — [Agents](https://agentclientprotocol.com/get-started/agents), [Registry](https://agentclientprotocol.com/get-started/registry.md), [Clients](https://agentclientprotocol.com/get-started/clients) [read]
- First-party ACP modes from large vendors arrived through 2026: GitHub Copilot CLI (public preview 2026-01-28), Cursor CLI (`agent acp`), JetBrains IDE support (beta from December 2025). — [GitHub changelog](https://github.blog/changelog/2026-01-28-acp-support-in-copilot-cli-is-now-in-public-preview/) [snippet], [Cursor docs](https://cursor.com/docs/cli/acp) [read], [JetBrains](https://blog.jetbrains.com/ai/2025/12/bring-your-own-ai-agent-to-jetbrains-ides/) [snippet]
- JetBrains describes ACP as "The 'LSP Moment' for AI Agents" (WebStorm blog, August 2026). — [JetBrains WebStorm blog](https://blog.jetbrains.com/webstorm/2026/08/the-lsp-moment-for-ai-agents-webstorm-acp/) [snippet; title only]
- The Codex ACP adapter moved under the ACP organisation (`agentclientprotocol/codex-acp`); the Claude adapter remains under Zed. Neither is published by the model vendor. — [Agents page](https://agentclientprotocol.com/get-started/agents) [read]
- Hub-style products built on ACP exist in numbers: e.g. a desktop app "for 14 agents", multi-agent workbenches with worktrees, mobile remotes, and messaging bridges. — [Clients page](https://agentclientprotocol.com/get-started/clients) [read]. An awesome-list entry describes Paseo as running Claude Code, Codex, OpenCode and 30+ other agents through ACP. — search summary of [awesome-agent-orchestrators](https://github.com/andyrewlee/awesome-agent-orchestrators) / [awesome-cli-coding-agents](https://github.com/bradAGI/awesome-cli-coding-agents) [snippet]
- Counter-examples: the same lists describe an Electron orchestrator that drives Codex through app-server JSON-RPC directly; tmux-based runners remain numerous; one project decided on 2026-11-21 against wrapping Claude Code and Codex with ACP while borrowing its data shapes. — [awesome lists](https://github.com/andyrewlee/awesome-agent-orchestrators) [snippet], [usine #1378](https://github.com/basaltbytes/usine/issues/1378) [read]
- Microsoft/VS Code has not adopted ACP natively. — [Clients page](https://agentclientprotocol.com/get-started/clients) [read] (absence of a first-party entry); background in [The Register, Oct 2025](https://www.theregister.com/2025/10/07/jetbrains_acp_vs_code/) [snippet; title only]

### Inferences
- Three practical tiers emerge among 2026 hub builders: (1) ACP-first for breadth; (2) native protocol per agent for depth (a few agents, more maintenance); (3) tmux/PTY for zero-integration parity. Products that advertise "30+ agents" are on tier 1; products focused on one or two agents tend to tier 2.
- For a product designer, ACP is a safe bet for "launch and drive a local agent" and for a registry-backed agent picker. It is not yet a bet that covers remote hosting, unattended/always-on agents, or cross-device continuity; those need the hub's own transport and an agent-initiated channel (MCP pull or equivalent) until the remote transport and post-Preview v2 work land.
- The direction of the ACP roadmap (remote transport WG, background work, replay/idempotency, auth-state query, session status/archive) is exactly the hub feature set, which suggests the gaps are recognised and being closed, but on a timescale of quarters.

### Gaps
- No survey, adoption statistic or explicit recommendation from named hub-building teams was found; the "what builders recommend" conclusion is inferred from product listings and one project issue.
- Whether Anthropic or OpenAI plan first-party ACP support (rather than relying on adapters) could not be confirmed.
- VS Code's current official position on ACP in late 2026 was not confirmed from a primary source.

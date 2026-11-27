# Always-on / resident personal agents as a hub's "central controller" (state: November 2026)

> ⚠️ 历史调研档：这是 2026-11-24 的外部生态调研快照，不是 OC 的现行产品合同；现状以 `docs/design/` 和当前源码为准。

Reading notes for the report writer:

- "Verified" below means I read the vendor's own documentation page in this session (November 2026). "Secondary" means a search-result summary of a third-party article or a mirror; treat those as leads, not facts.
- These products change weekly. Version-specific details (command names, flags, defaults) were correct on the pages read on 2026-11-24 and are marked where older.
- Two name clashes to keep straight: (1) **ACP = Agent Client Protocol** (editor/harness protocol) in OpenClaw, Goose and Hermes; the Hermes doc index spells it "Agent Context Protocol" in one place, which I believe is a slip in a summary, not a different protocol. (2) OpenClaw has both `openclaw acp` (OpenClaw *is* the ACP server) and "ACP agents" (OpenClaw *drives* another harness through `acpx`).

---

## 1. Form and runtime: how each agent is installed, how it stays alive, which chat channels reach it

### Takeaway
Two families exist. Self-hosted "gateway" agents (OpenClaw and its derivatives, Hermes, Letta Code, NanoClaw) are one long-running process installed as an OS service, and every proactive feature (cron, webhooks, channels) dies when that process stops. Vendor-hosted agents (Claude Code cloud scheduled tasks, Devin, Manus, Jules, the Chinese cloud "Claw" products) stay alive in the vendor's cloud but are only reachable through the vendor's own apps and triggers.

### Cited Findings

**OpenClaw (ex Clawdbot/Moltbot) — verified**
- Install: `curl -fsSL https://openclaw.ai/install.sh | bash` (macOS/Linux), `iwr -useb https://openclaw.ai/install.ps1 | iex` (Windows), or `npx openclaw@latest`; needs Node 24.16+ or 26.1+ (26 recommended). The installer starts an onboarding wizard. — [OpenClaw getting started](https://docs.openclaw.ai/start/getting-started)
- Keep-alive: onboarding asks "Keep OpenClaw running in the background?"; manual path is `openclaw gateway install` / `start` / `status`. It becomes a LaunchAgent on macOS, a systemd user unit on Linux/WSL2, and a Scheduled Task on native Windows (Startup-folder login item as fallback). Default port 18789; `openclaw dashboard` opens the Control UI. — [OpenClaw getting started](https://docs.openclaw.ai/start/getting-started)
- Channels listed on that page: Discord, Feishu, iMessage, Matrix, Microsoft Teams, Signal, Slack, Telegram, WhatsApp, Zalo "and more"; Telegram is suggested as fastest (bot token only). — [OpenClaw getting started](https://docs.openclaw.ai/start/getting-started)
- Cron runs inside the Gateway process; if the Gateway is not running continuously, scheduled jobs do not run. — [OpenClaw FAQ](https://docs.openclaw.ai/faq)
- Secondary: the Gateway is one process holding sessions, memory, channels, cron, webhooks and sub-agents. — [DEV Community guide](https://dev.to/hex_agent/openclaw-gateway-understanding-the-engine-behind-your-ai-agent-no1)

**OpenClaw derivatives (mostly secondary; figures disagree between articles)**
- NanoClaw: built on the Claude Agent SDK ("running Claude Code directly"); channels feed SQLite, a polling loop, then a container running the agent, in a single Node.js process; sandboxes are Docker, Docker Sandboxes (micro-VM) or Apple Container; channel adapters include Telegram, Discord, WhatsApp, Slack, local CLI (in the newer layout channels live on a long-lived branch). Official repo is now `nanocoai/nanoclaw` (previously `qwibitai/nanoclaw`). — [NanoClaw README](https://raw.githubusercontent.com/nanocoai/nanoclaw/HEAD/README.md); [NanoClaw releases](https://github.com/nanocoai/nanoclaw/releases)
- PicoClaw (Sipeed): tiny agent for ~$10 Linux boards, about 10 MB RAM; config in `~/.picoclaw/config.json`. One article says Go, another table says Rust/C — conflicting. — [DEV overview](https://dev.to/therabbithole/beyond-openclaw-the-rise-of-the-lightweight-ai-agent-ecosystem-in-2026-j91); [PicoClaw MCP docs mirror](https://www.mintlify.com/sipeed/picoclaw/features/mcp)
- ZeroClaw: small Rust binary (one article says 3.4 MB) pitched at production efficiency; has a gateway dashboard and a `zeroclaw config set` CLI. — [KDnuggets list](https://www.kdnuggets.com/5-lightweight-and-secure-openclaw-alternatives-to-try-right-now); [ZeroClaw MCP docs](https://docs.zeroclawlabs.ai/master/en/tools/mcp.html)
- IronClaw: security-focused (WebAssembly sandbox, capability permissions, TEE-backed execution); stores MCP servers in `~/.ironclaw/mcp-servers.json`. — [KDnuggets list](https://www.kdnuggets.com/5-lightweight-and-secure-openclaw-alternatives-to-try-right-now); [ironclaw source on docs.rs](https://docs.rs/crate/ironclaw/latest/source/src/tools/mcp/config.rs)
- Addition worth knowing: NVIDIA publishes "NemoClaw" documentation with separate guides for running OpenClaw and Hermes in managed sandboxes, including an MCP-server setup page for each. I only saw the page titles. — [NemoClaw: OpenClaw MCP](https://docs.nvidia.com/nemoclaw/user-guide/openclaw/manage-sandboxes/set-up-mcp-servers); [NemoClaw: Hermes MCP](https://docs.nvidia.com/nemoclaw/user-guide/hermes/manage-sandboxes/set-up-mcp-servers)
- Other names that appear in comparisons but that I did not research: NanoBot, NullClaw, TinyClaw, ZeptoClaw. — [Medium comparison](https://evoailabs.medium.com/openclaw-nanobot-picoclaw-ironclaw-and-zeroclaw-this-claw-craziness-is-continuing-87c72456e6dc)

**Hermes Agent (Nous Research, MIT) — verified**
- Install: `curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash` (Linux, macOS, WSL2); also desktop bundles, Docker, Nix, native Windows, Android/Termux. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Keep-alive: `hermes gateway install` (user service), `sudo hermes gateway install --system` (boot-time service on Linux), `hermes gateway` (foreground); on Windows the gateway runs as a Scheduled Task. — [Hermes cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron); [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Channels: 21+ platforms (19 native plus IRC and Teams via plugins): Telegram, Discord, Slack, WhatsApp, Signal, SMS, Email, Matrix, Mattermost, Home Assistant, DingTalk, Feishu/Lark, Google Chat, LINE, WeCom, Weixin/WeChat (iLink Bot API), QQ Bot, iMessage (BlueBubbles/Photon), ntfy, Open WebUI, A2A, generic Webhooks, and more. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- It also exposes an OpenAI-compatible API server and can be embedded as a Python library. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)

**Goose (now an Agentic AI Foundation project)**
- Goose is described as "an open source AI agent runtime hosted at the Agentic AI Foundation"; the repo is `aaif-goose/goose` (formerly `block/goose`). — [AAIF blog](https://aaif.io/blog/goose-doubles-down-on-open-in-latest-two-releases); [goose releases](https://github.com/aaif-goose/goose/releases)
- Goose is a desktop app + CLI, not a channel gateway: I found no first-party chat-channel gateway in this research (see Gaps).

**Letta Code (Letta-based personal agent) — verified for channels**
- Channels (beta): Telegram, Slack, Discord, WhatsApp, Signal, plus custom channels; they run only on the local backend. Keep `letta server --backend local --channels <channel>` running on the machine that stores the agents. — [Letta Code channels](https://docs.letta.com/letta-code/channels)
- Secondary: `letta server` uses an outbound WebSocket (no ports to open, no reverse proxy), registers the machine as a named "remote environment" selectable in chat.letta.com. — [Letta blog: remote environments](https://letta.com/blog/remote-environments-for-letta-code)
- LettaBot, the earlier multi-channel bot, is no longer maintained; Letta points to Channels + Remote Environments. — [lettabot repo](https://github.com/letta-ai/lettabot)

**Claude Code (Anthropic) — verified**
- Four separate "works without you" features, none of which is a classic gateway:
  - **Cloud scheduled tasks (formerly "routines", research preview)**: a saved prompt + repositories + connectors that runs on Anthropic-managed cloud (or an organisation's self-hosted environment). Pro, Max, Ultra, Team, Enterprise. Managed at claude.ai/code/routines or `/schedule`. — [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)
  - **Channels (research preview)**: an MCP server that pushes events into an already-running local session; Telegram, Discord, iMessage plugins ship in the preview; "Events only arrive while the session is open, so for an always-on setup you run Claude in a background process or persistent terminal." Requires claude.ai or Console authentication; Team/Enterprise must enable it. — [Claude Code channels](https://code.claude.com/docs/en/channels)
  - **Remote Control**: `claude remote-control` (server mode, default capacity 32 concurrent sessions, optional `--spawn worktree`), `claude --remote-control`, or `/remote-control`; drives a local session from claude.ai or the mobile app. Subscription only; API keys not supported. — [Claude Code Remote Control](https://code.claude.com/docs/en/remote-control)
  - **Claude in Slack**: an `@Claude` mention spawns a cloud session. — [Claude Code channels, comparison table](https://code.claude.com/docs/en/channels)

**Codex (OpenAI)**
- Codex app automations are background tasks; in Git repos you choose local project or a new worktree; "for project-scoped automations, the app needs to be running, and the selected project needs to be available on disk." "Thread automations are heartbeat-style recurring wake-up calls attached to the current thread." — [Codex automations](https://developers.openai.com/codex/app/automations)

**Devin (Cognition), Manus (now part of Meta), Jules (Google)** — cloud only
- Devin runs each session in its own isolated VM with its own terminal and browser. — [Cognition blog, 2026-03-19](https://cognition.com/blog/devin-can-now-manage-devins)
- Manus Scheduled Tasks 2.0 launched 18 May 2026; runs can continue in the same task or start a new one and inherit Project context (files, connectors, skills). Manus's site banner states it is now part of Meta. — [Manus blog](https://www.manus.im/blog/manus-schedules); [Manus scheduled tasks docs](https://manus.im/docs/features/scheduled-tasks)
- Jules gained scheduled tasks ("you define the cadence") in December 2025 (older fact). — [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/jules-proactive-updates/)

**Chinese-market personal work agents (2026) — news sources, mostly secondary**
- March 2026 wave: Tencent launched WorkBuddy (desktop work agent) and QClaw (tied to WeChat/QQ), plus OpenClaw versions integrated with WeCom and QQ and a Tencent Cloud Lighthouse deployment option. — [TechNode 2026-03-09](https://technode.com/2026/03/09/tencent-launches-openclaw-like-workplace-ai-agent-workbuddy/); [CnTechPost 2026-03-10](https://cntechpost.com/2026/03/10/tencent-expands-desktop-ai-lineup-qclaw); [Jiemian](https://en.jiemian.com/article/14103135.html)
- ByteDance ArkClaw: out-of-the-box cloud SaaS version of OpenClaw, linked to Feishu/Lark. Moonshot Kimi Claw: native OpenClaw integration (cloud-hosted). MiniMax MaxClaw: cloud-hosted assistant built on OpenClaw. Zhipu AutoClaw: local OpenClaw build with 50+ preinstalled skills, plus a cloud variant with Alibaba Cloud AgentBay. Alibaba: JVS Claw (mobile app to deploy OpenClaw) and QoderWork. — [TechNode 2026-03-10](https://technode.com/2026/03/10/openclaw-sparks-boom-as-chinese-firms-race-into-the-ai-agent-era/)
- Consolidation later in 2026: Tencent folded the QClaw product centre into WorkBuddy (one report gives 24 December as QClaw's final day); Alibaba consolidated QoderWork, Wukong and MuleRun under Qwen; ByteDance likewise moved to one branded agent. — [KuCoin news flash](https://www.kucoin.com/news/flash/chinese-tech-giants-consolidate-ai-agent-portfolios-shift-toward-super-workbench-era); [TMTPost](https://www.tmtpost.com/8146181.html). Timeline conflict: Tencent's own site announced an international QClaw beta in April 2026 — [Tencent](https://www.tencent.com/en-us/articles/2202318.html)
- WorkBuddy connects to WeCom via long-connection (Bot ID + Secret) or URL callback (Token + EncodingAESKey), needs WorkBuddy 4.6.4+. — [Tencent Cloud doc](https://cloud.tencent.com/document/product/1831/134441)
- Kimi Claw offers a web terminal and an option to link an existing OpenClaw; MaxClaw is packaged around MiniMax models and ready-made "Experts" (vendor-adjacent comparison site, prices conflict between sources). — [MyClaw comparison](https://myclaw.ai/blog/maxclaw-vs-kimi-claw)

### Inferences
- Most of the Chinese "Claw" products (ArkClaw, Kimi Claw, MaxClaw, AutoClaw, QClaw, JVS Claw) are OpenClaw distributions, so whatever a hub does for OpenClaw (MCP server entry, webhook wake, skills) is likely to apply to them, subject to what each vendor's packaging exposes. WorkBuddy and Qwen's consolidated agent are separate codebases and need their own check.
- "Always-on" is a property of the host process, not the agent. A hub cannot assume the resident agent is awake; it has to tolerate hours of silence (laptop asleep, gateway stopped).
- Claude Code and Codex are not resident agents by default; they become one only when the user keeps a session/app running (Channels, Remote Control server, Codex app) or uses the cloud scheduler.

### Gaps
- Goose: I could not confirm any first-party chat-channel gateway (Telegram etc.); search returned nothing on it.
- Gemini CLI / Gemini "agent mode" as a resident agent: not researched beyond Jules.
- IronClaw, PicoClaw, ZeroClaw: daemon install commands, channel lists, cron/heartbeat were not confirmed from primary docs.
- ChatGPT agent / OpenAI hosted scheduled tasks outside the Codex app: not confirmed.
- Chinese products: I found news coverage, not product documentation, for ArkClaw, Kimi Claw, MaxClaw, AutoClaw, Qwen's agent. Their exact channels and keep-alive are unverified.

---

## 2. Extension surface: remote MCP (streamable HTTP, OAuth, DCR), skills/plugins, scheduling, inbound wake-ups

### Takeaway
Remote MCP over streamable HTTP with browser OAuth is now supported by every major agent whose docs I could read (OpenClaw, Hermes, Claude Code, Codex CLI, Devin), and cron-style scheduling is nearly universal. Inbound "wake me now" is the fragmented part: OpenClaw and Hermes have authenticated HTTP webhooks, Claude Code has a per-task `/fire` endpoint and a preview push channel, and the rest have nothing a third party can call.

### Cited Findings

**OpenClaw — verified**
- MCP client: saved server definitions under `mcp.servers`; transports stdio, SSE, and streamable HTTP. **If `transport` is omitted for a URL server, OpenClaw uses `sse`**; streamable HTTP needs `"transport": "streamable-http"`. — [OpenClaw MCP transports](https://docs.openclaw.ai/cli/mcp/transports)
- One-line add: `openclaw mcp set docs '{"url":"https://mcp.example.com/mcp","transport":"streamable-http","auth":"oauth","oauth":{"scope":"docs.read"}}'`, then `openclaw mcp login <name>`. With the Gateway running, login returns a sign-in link and the provider redirects to the Gateway callback; with it stopped, a loopback listener is used; `--callback-url` lets the user paste a failed redirect. — [OpenClaw MCP transports](https://docs.openclaw.ai/cli/mcp/transports)
- OAuth tokens, "client registration secrets", discovery metadata and the PKCE verifier are stored in `<state-dir>/state/openclaw.sqlite`; static `Authorization` headers are ignored while `auth: "oauth"` is set. The page mentions stored dynamic-client-registration secrets but does not describe the registration flow or Client ID Metadata Documents. — [OpenClaw MCP transports](https://docs.openclaw.ai/cli/mcp/transports)
- CLI verbs: `list, show, status, doctor, probe, add, set, configure, tools, login, logout, reload, unset`; OAuth can also be started "from a direct chat". — [OpenClaw MCP CLI](https://docs.openclaw.ai/cli/mcp)
- OpenClaw as MCP **server**: `openclaw mcp serve` exposes Gateway conversations over stdio with tools `conversations_list`, `messages_read`, `events_wait`, `messages_send`, `permissions_respond`; has a `--claude-channel-mode` option. — [OpenClaw MCP CLI](https://docs.openclaw.ai/cli/mcp)
- Scheduling: `openclaw automations` (alias `openclaw cron`); jobs target the main, current, isolated or a custom session; output goes to a chat channel, a webhook, or nowhere. — [OpenClaw cron jobs](https://docs.openclaw.ai/automation/cron-jobs)
- Heartbeat is being retired: heartbeat monitors are replaced by ordinary automation jobs; `openclaw doctor --fix` converts them; "Runtime no longer reads" `HEARTBEAT.md`. A fresh "Proactive check" job runs every 30 minutes. (Older guides that describe HEARTBEAT.md as live are out of date.) — [OpenClaw heartbeat migration](https://docs.openclaw.ai/gateway/heartbeat)
- Inbound webhooks (disabled by default): enable `hooks: { enabled: true, token: "...", path: "/hooks", allowedAgentIds: ["main"] }`; send `Authorization: Bearer <token>`; query-string tokens are rejected. — [OpenClaw webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks)
  - `POST /hooks/wake` with `{"text": "...", "mode": "now", "agentId": "main"}` queues a trusted notification for the agent's main session; 200 returns `eventOutcome` `queued` or `coalesced`. "Wake text is a system event, so send only short notifications you control."
  - `POST /hooks/agent` with `message` submits an agent turn (isolated session by default); 200 + `runId` means admitted, not finished; `waitForCompletion: true` holds the request; `Idempotency-Key` supported; can deliver the result to a chat `channel` + `to`.
  - `POST /hooks/<name>` mapped hooks transform arbitrary payloads. Security note: keep endpoints on loopback, a tailnet, or a trusted reverse proxy.
- Gmail inbox triggers through Google Pub/Sub; "standing intents" are event-triggered work. — [OpenClaw cron jobs](https://docs.openclaw.ai/automation/cron-jobs)

**Hermes Agent — verified**
- MCP client: `mcp_servers` in `~/.hermes/config.yaml`; stdio (`command/args/env`) or HTTP (`url/headers`); streamable HTTP is the normal HTTP transport, `transport: sse` is legacy. — [Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)
- OAuth: set `auth: oauth`; Hermes handles discovery, PKCE, token exchange and refresh; identifies itself with a **Client ID Metadata Document where supported and falls back to Dynamic Client Registration**; tokens cached at `~/.hermes/mcp-tokens/<server>.json`; servers supporting neither need a pre-registered `client_id`/`client_secret`. `hermes mcp login <name>` completes OAuth; there is a guide for OAuth over SSH/remote hosts. — [Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp); [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Config hot-reload: `/reload-mcp` in a session; a running gateway watches `config.yaml` and applies changes within about a minute. MCP sampling is on by default; elicitation is a config key. — [Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)
- There is an MCP catalog (`hermes mcp catalog`, `hermes mcp install <name>`) and presets (`hermes mcp add <name> --preset codex`); the page documents only the preset form of `add`. — [Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)
- Hermes as MCP server moved out of core: `hermes mcp serve` "used to be built in" and now ships as the `mcp-serve` plugin (`hermes plugins install mcp-serve`). — [Hermes MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp)
- Cron: created in chat (`/cron add "every 1h" "..." --skill x`), CLI (`hermes cron create "every 2h" "..."`), or natural language; the gateway "ticks the scheduler every 60 seconds, running any due jobs in isolated agent sessions"; gateway must be running. Delivery targets: `origin`, `local`, `telegram`, `discord:#channel`, `all`; replying `[SILENT]` suppresses delivery. — [Hermes cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron)
- Cheap polling gate: a job's `--script` runs first; if its last stdout line is `{"wakeAgent": false}` the agent run is skipped at zero token cost; `--no-agent` delivers script stdout verbatim. — [Hermes cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron)
- Inbound webhooks: `WEBHOOK_ENABLED=true`, default port 8644, `POST /webhooks/<route-name>`; each route has an HMAC secret (`X-Hub-Signature-256` for GitHub, or `X-Webhook-Signature-V2` + `X-Webhook-Timestamp` within ±300 s); a `prompt` template with `{dot.notation}` fields; `deliver` to `log`, `telegram`, `discord`, `slack`, `github_comment`, etc. `hermes webhook subscribe <name> --prompt ... --deliver telegram` goes live without a gateway restart, and the agent can run it itself via the `webhook-subscriptions` skill. — [Hermes webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks)
- Skills (SKILL.md format, Skills Hub, about 90 bundled and 60 optional) and plugins (tools, hooks, a reviewed plugin catalog) are both first-class. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)

**Claude Code — verified**
- Remote MCP: `claude mcp add --transport http <name> <url>`; OAuth via `/mcp` in a session or `claude mcp login <name>` headless; supports Dynamic Client Registration and Client ID Metadata Documents; servers supporting neither need `--client-id` / `--client-secret` / `--callback-port`. `headersHelper` runs a command to mint headers; `list_changed` notifications refresh tools without reconnecting. — [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- Cloud scheduled tasks use the account's claude.ai **connectors** (all included by default); MCP servers added locally with `claude mcp add` do not appear and must be added as a connector at claude.ai/customize/connectors or declared in a committed `.mcp.json`. — [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)
- Triggers for cloud scheduled tasks: schedule (cron expressions "that run more often than once per hour are rejected"), API, and GitHub events. — [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)
- API trigger: `POST https://api.anthropic.com/v1/claude_code/routines/<trigger_id>/fire` with `Authorization: Bearer <task token>` and header `anthropic-beta: experimental-cc-routine-2026-04-01`; optional body `{"text": "..."}`; returns a `claude_code_session_url`. The text arrives wrapped in a `<routine-fire-payload>` block labelled as untrusted, so the saved prompt must opt in to acting on it. "The `/fire` endpoint is available to claude.ai users only." Limits: 100 scheduled runs/hour per account; 30 API fires/hour per task. — [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)
- Push into a live session: a channel is an MCP server declaring the `claude/channel` capability, opted in per session with `--channels`; during the preview only plugins on an Anthropic-maintained (or org) allowlist register; custom ones need `--dangerously-load-development-channels`. Channels can relay permission prompts to the remote user. "Being in `.mcp.json` isn't enough to push messages." — [Claude Code channels](https://code.claude.com/docs/en/channels); [Claude Code MCP](https://code.claude.com/docs/en/mcp)

**Codex (OpenAI)**
- MCP in CLI and IDE extension over stdio and streamable HTTP; the docs warn that local MCP servers and transports may not be available in the cloud. — [Codex MCP](https://developers.openai.com/codex/mcp.md)
- Secondary: URL-only add then `codex mcp login <name>` for browser OAuth. — [Composio guide](https://composio.dev/blog/how-to-mcp-with-codex)
- Custom remote MCP in Codex cloud tasks: a third-party guide says it "hasn't shipped"; an OpenAI community thread asks the same with no official answer. Unconfirmed either way. — [Composio guide](https://composio.dev/blog/how-to-mcp-with-codex); [OpenAI community thread](https://community.openai.com/t/custom-mcp-server-in-codex-web/1378356)
- ChatGPT web uses remote MCP tools through "plugins" that package an MCP connection; workspace admins control availability. — [OpenAI MCP docs](https://learn.chatgpt.com/docs/extend/mcp)

**Goose**
- 75+ documented MCP configurations over stdio and streamable HTTP; release notes mention secure token transport in OAuth and proactive token refresh. — [AAIF blog](https://aaif.io/blog/goose-doubles-down-on-open-in-latest-two-releases); [goose releases](https://github.com/aaif-goose/goose/releases)
- Scheduling: `goose schedule` adds a job with an ID, a cron expression and a recipe source; list/remove/run-now; each run creates a session linked to the schedule; built-in cron scheduler is default with an optional Temporal scheduler. — [goose schedule CLI (docs mirror)](https://www.mintlify.com/block/goose/api/cli/schedule); [goose PR 3452](https://github.com/aaif-goose/goose/pull/3452.diff)
- Recipes (reusable packaged workflows) now launch only with consent. — [goose releases](https://github.com/aaif-goose/goose/releases)

**Letta Code**
- `letta cron` handles heartbeats and scheduled tasks inside remote environments; jobs are silent by default and can auto-deliver with `--deliver channel:chatId`. (Search summary of Letta docs.) — [Letta Code channels docs](https://docs.letta.com/letta-code/channels/index.md)

**NanoClaw, ZeroClaw, PicoClaw, IronClaw**
- NanoClaw: scheduled tasks with optional script gates that avoid waking the agent when there is no work; newer releases removed the six scheduling MCP tools from agent containers in favour of host-side `ncl tasks` commands; MCP servers can use streamable HTTP. — [NanoClaw releases](https://github.com/nanocoai/nanoclaw/releases)
- ZeroClaw: MCP is **disabled by default**, turned on with `mcp.enabled`, servers under `mcp.servers` (stdio: command/args/env; http/sse: url/headers); editable via the gateway dashboard or `zeroclaw config set`. — [ZeroClaw MCP docs](https://docs.zeroclawlabs.ai/master/en/tools/mcp.html)
- PicoClaw: `picoclaw mcp add` with `--transport http` and an optional auth header; `mcp list/test/edit`; the `sse` option uses the same streamable HTTP transport plus the standalone SSE listener for server-initiated notifications. — [PicoClaw MCP docs mirror](https://www.mintlify.com/sipeed/picoclaw/features/mcp)
- IronClaw: MCP config persisted in `~/.ironclaw/mcp-servers.json` (source file only). — [ironclaw on docs.rs](https://docs.rs/crate/ironclaw/latest/source/src/tools/mcp/config.rs)

**Devin, Manus**
- Devin custom MCP: three transport types; auth is None, Auth Header, or OAuth; for OAuth "Devin prompts you to complete the OAuth flow during your first session"; fixed callback `https://api.devin.ai/mcp/oauth/callback`; providers without dynamic client registration need a pre-registered client ID/secret. Menu path differs across doc versions (Settings > MCP Marketplace / Settings > Connections > MCP servers / Customize > MCPs). — [Devin MCP docs](https://docs.devin.ai/work-with-devin/mcp)
- Manus: native MCP connectors and connectors inherited by scheduled tasks via Project context. — [Manus blog](https://www.manus.im/blog/manus-schedules)

**Chinese products**
- WorkBuddy has a "Connectors" entry at the bottom-left of the chat box and ships some MCP connectors preinstalled (CloudBase example); it has an "Automation" feature used for timed pipelines (third-party column). — [CloudBase docs](https://docs.cloudbase.net/en/ai/cloudbase-ai-toolkit/ide-setup/workbuddy); [Tencent Cloud developer article](https://cloud.tencent.com/developer/article/2737059)

### Inferences
- A hub should publish a **streamable HTTP** MCP endpoint and tell OpenClaw users to set the transport explicitly, because OpenClaw defaults a bare URL to SSE.
- A hub's OAuth server should support Client ID Metadata Documents and Dynamic Client Registration together: Hermes and Claude Code try CIMD first and fall back to DCR; Devin and others fall back to pre-registered clients. Offering a static bearer-token header as a third option covers PicoClaw, ZeroClaw and any client with weak OAuth.
- Scheduling granularity differs by orders of magnitude: Hermes ticks every 60 s, OpenClaw's proactive check defaults to 30 min, Claude Code cloud tasks cannot run more often than hourly. A hub that relies only on a periodic check-in must accept up to an hour of latency on the slowest agent.
- Script gates (Hermes `{"wakeAgent": false}`, NanoClaw script gates) are the cheap way to poll a hub: a hub that offers one unauthenticated-cost "anything for me?" HTTP check lets these agents poll every minute without spending tokens.

### Gaps
- OpenClaw: I did not confirm whether DCR or CIMD is used during OAuth; the docs only mention stored registration secrets.
- Codex cloud: custom remote MCP support is unconfirmed. Codex app automations: whether an outside system can trigger one is not documented in what I read.
- Goose: remote-MCP OAuth behaviour (DCR/CIMD) was not confirmed from the docs themselves; no inbound webhook found.
- Letta Code: MCP (remote HTTP/OAuth) was not covered on the pages read.
- Jules: no evidence of an MCP client surface or a public trigger API in this search. Manus: whether users can add arbitrary custom remote MCP servers is unclear from the sources read.
- WorkBuddy, Kimi Claw, ArkClaw, MaxClaw, AutoClaw, Qwen agent: no official documentation found for adding a custom remote MCP server, OAuth, or inbound webhooks.

---

## 3. How each agent drives coding agents

### Takeaway
Three mechanisms coexist: native sub-agents (everyone), an ACP client that runs Claude Code/Codex/Gemini as a managed session (OpenClaw via `acpx`, Goose via ACP providers), and plain CLI driving through a shell or tmux (Hermes skills). Only OpenClaw documents binding a chat thread to a persistent, resumable external coding session.

### Cited Findings

**OpenClaw — verified**
- "ACP agents" run external harnesses through the official `@openclaw/acpx` runtime plugin. Named harnesses: Claude Code, Cursor, Copilot, Droid, OpenClaw ACP, OpenCode, Gemini CLI, plus other acpx harnesses. Codex can run through ACP, but the native Codex app-server plugin is the default Codex path (`/codex bind`, `/codex threads`). — [OpenClaw ACP agents](https://docs.openclaw.ai/tools/acp-agents)
- Spawn with `/acp spawn` or the `sessions_spawn` tool with `runtime:"acp"`; parameters include `task, agentId, thread, mode, cwd, label, resumeSessionId, streamTo, model, thinking`. Flags `--bind here|off` and `--thread auto|here|off` bind the current conversation or a channel thread to a persistent ACP session; persistent bindings are configured in `bindings[]`. — [OpenClaw ACP agents](https://docs.openclaw.ai/tools/acp-agents)
- Session keys: ACP `agent:<agentId>:acp:<uuid>`; sub-agent `agent:<agentId>:subagent:<uuid>`. — [OpenClaw ACP agents](https://docs.openclaw.ai/tools/acp-agents)
- Permission "yolo" switch for acpx sessions: `plugins.entries.acpx.config.permissionMode=approve-all`. — [OpenClaw FAQ](https://docs.openclaw.ai/faq)
- Per-session `mcpServers` requests are rejected in bridge mode: "Configure MCP on the OpenClaw Gateway or agent instead." — [OpenClaw `acp` CLI doc, v2026.10.9 snapshot](https://app.unpkg.com/openclaw@2026.10.9/files/docs/cli/acp.md)
- Reverse direction: `openclaw acp` exposes a Gateway session as an ACP server over stdio or WebSocket for IDE clients; `openclaw mcp serve` lets Codex or Claude Code connect as an MCP client to existing channel conversations. — [OpenClaw ACP agents](https://docs.openclaw.ai/tools/acp-agents)
- Native sub-agents: background runs in their own session, isolated by default, no session/message tools by default, cheaper model via `agents.defaults.subagents.model`, `context: "fork"` to inherit the transcript; nesting depth and child limits are configurable. — [OpenClaw sub-agents](https://docs.openclaw.ai/tools/subagents)

**Hermes Agent — verified**
- Bundled skill `claude-code` (with sibling skills `codex`, `hermes-agent`, and optional `opencode`). Default is print mode: `claude -p '...' --allowedTools 'Read,Edit' --max-turns 10`. Multi-turn work uses tmux: `tmux new-session -d -s claude-work`, `tmux send-keys`, `tmux capture-pane -p -S -50`. — [Hermes claude-code skill](https://hermes-agent.nousresearch.com/docs/user-guide/skills/bundled/autonomous-ai-agents/autonomous-ai-agents-claude-code)
- Resume: `--output-format json` returns a `session_id`; `--resume <id>`, `--continue`, `--fork-session`. Worktrees: `claude -w feature-x --tmux`. Permission prompts stay on by default; `--dangerously-skip-permissions` only when explicitly requested and sandboxed. — [Hermes claude-code skill](https://hermes-agent.nousresearch.com/docs/user-guide/skills/bundled/autonomous-ai-agents/autonomous-ai-agents-claude-code)
- Native delegation: `delegate_task` spawns isolated child agents (own conversation and terminal); there is a subagent lifecycle API and "delegation provider plugins". An optional "Codex App-Server Runtime" exists. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Hermes's ACP support is as a **server** ("Use Hermes inside ACP-compatible editors"); I found no official documentation of Hermes acting as an ACP client to Claude Code. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Kanban: a durable SQLite board; the dispatcher runs inside the gateway, ticks every 60 s and spawns the assigned Hermes profile as a separate process. The page's examples spawn Hermes profiles only; it does not describe external CLIs as workers. — [Hermes Kanban](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban)

**Goose**
- "ACP providers": goose wraps ACP agents as model providers — Claude ACP (wraps `claude-agent-acp`, uses the same Claude subscription as the CLI) and Codex ACP (`codex-acp`); binaries must be on PATH and authenticated; goose extensions are passed through to the wrapped agent as MCP servers. — [goose ACP providers](https://block.github.io/goose/docs/guides/acp-providers); [goose-docs mirror](https://goose-docs.ai/docs/guides/acp-providers)
- Release notes: resuming failed or cancelled delegate subagents; a view-only subagent session link in the UI. — [goose changelog (third-party aggregator)](https://www.gradually.ai/changelogs/goose/)

**NanoClaw**
- Runs the Claude Agent SDK inside each container, so the "coding agent" is the agent itself; advertises "agent swarms" (teams of specialised agents). — [NanoClaw README](https://raw.githubusercontent.com/nanocoai/nanoclaw/HEAD/README.md)

**Vendor-hosted**
- Devin: a coordinator session breaks a task into pieces, assigns each to a "managed Devin" in its own VM, monitors, messages children mid-task, pauses or terminates children, compiles results. Published 19 March 2026. — [Cognition blog](https://cognition.com/blog/devin-can-now-manage-devins)
- Claude Code Remote Control shows the progress of subagents and dynamic workflows across connected devices; stopping one from the phone stops it locally. — [Claude Code Remote Control](https://code.claude.com/docs/en/remote-control)

### Inferences
- For a hub, "the resident agent drives coding agents" and "the hub dispatches coding agents" are substitutes. With OpenClaw the resident agent can hold a steerable Claude Code/Codex session itself (acpx); with Hermes it shells out; with cloud agents it cannot reach the user's machine at all. A hub that wants uniform behaviour should expose dispatch as its own MCP tools (create task, read status, send follow-up) rather than depend on each resident agent's spawning mechanism.
- Because OpenClaw rejects per-session MCP servers in bridge mode and Goose forwards its own extensions to wrapped agents, hub MCP access for workers must be configured once at the resident agent/gateway level, not injected per session.

### Gaps
- OpenClaw steer syntax, concurrency numbers and `/subagents` verbs live on child pages I did not read.
- Whether Hermes Kanban can assign cards to non-Hermes workers (Claude Code, Codex) is not stated on the page.
- Letta Code subagents and driving of other coding agents: not covered on pages read.
- Chinese products: no public detail found on how they spawn coding agents (beyond being OpenClaw distributions).

---

## 4. What the user must do today to connect each agent to a third-party hub

### Takeaway
For every agent with a documented remote-MCP path the connection is the same two moves — register the hub's MCP URL, then approve in a browser — but the first move ranges from one CLI line (OpenClaw, Claude Code, Codex) through hand-editing YAML (Hermes) to a web settings form (Devin, claude.ai connectors). Making the agent also check in or be woken takes a second, agent-specific step everywhere.

### Cited Findings

| Agent | Step 1: register hub MCP | Step 2: authorise | Step 3: make it proactive | Source |
|---|---|---|---|---|
| OpenClaw | `openclaw mcp set <name> '{"url":..., "transport":"streamable-http", "auth":"oauth"}'` (CLI/JSON; Control UI exists) | `openclaw mcp login <name>` returns a sign-in link, callback lands on the Gateway; can also start from a direct chat | `openclaw automations create ...` for a periodic job; optionally enable `hooks` + give the hub the hook token so it can `POST /hooks/wake` | [transports](https://docs.openclaw.ai/cli/mcp/transports), [MCP CLI](https://docs.openclaw.ai/cli/mcp), [cron](https://docs.openclaw.ai/automation/cron-jobs), [webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks) |
| Hermes | Edit `~/.hermes/config.yaml` → `mcp_servers.<name>: {url, auth: oauth}` (or a catalog/preset entry); gateway auto-reloads within ~1 min | `hermes mcp login <name>` (CIMD, then DCR) | `/cron add "every 15m" "..."` in chat; optionally `hermes webhook subscribe ...` and give the hub the route URL + HMAC secret | [MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp), [cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron), [webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks) |
| Claude Code (local) | `claude mcp add --transport http <name> <url>` | `/mcp` in session or `claude mcp login <name>` (DCR or CIMD) | Keep a session alive; for push the hub must ship a channel plugin on the allowlist, started with `--channels` | [MCP](https://code.claude.com/docs/en/mcp), [channels](https://code.claude.com/docs/en/channels) |
| Claude Code (cloud scheduled task) | Add the hub as a connector at claude.ai/customize/connectors (local `claude mcp add` entries do not carry over) | Connector OAuth in claude.ai | Create a task with `/schedule` or the web dialog; give the hub the per-task `/fire` URL and bearer token for on-demand runs | [scheduled tasks](https://code.claude.com/docs/en/routines) |
| Codex CLI | Add server by URL in config, | `codex mcp login <name>` (secondary source) | Codex app automation / thread automation; app must be running | [Codex MCP](https://developers.openai.com/codex/mcp.md), [Composio guide](https://composio.dev/blog/how-to-mcp-with-codex), [automations](https://developers.openai.com/codex/app/automations) |
| Devin | Web UI: add custom MCP (per user or org-wide by an admin) | OAuth prompted during first session; fixed callback URL | Not confirmed | [Devin MCP](https://docs.devin.ai/work-with-devin/mcp) |
| ZeroClaw | Set `mcp.enabled` then add under `mcp.servers` (dashboard or `zeroclaw config set`) | Headers; OAuth not confirmed | Not confirmed | [ZeroClaw MCP](https://docs.zeroclawlabs.ai/master/en/tools/mcp.html) |
| PicoClaw | `picoclaw mcp add ... --transport http` with optional auth header | Header token; OAuth not confirmed | Not confirmed | [PicoClaw MCP mirror](https://www.mintlify.com/sipeed/picoclaw/features/mcp) |
| WorkBuddy | "Connectors" entry in the chat box | Not confirmed | "Automation" feature (third-party description) | [CloudBase docs](https://docs.cloudbase.net/en/ai/cloudbase-ai-toolkit/ide-setup/workbuddy) |

- A newly configured MCP server or skill may not appear in a Codex session that was already open; start a new session. — [Todoist help: Codex + MCP](https://www.todoist.com/help/articles/use-codex-with-todoist-cli-and-mcp-XgIvA7794)
- Hermes: an agent-created webhook subscription cannot grant itself elevated toolsets; those require a manual config edit. — [Hermes webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks)
- Hermes can import MCP servers, skills and instructions from Claude Code (`~/.claude`) and Codex (`~/.codex`) in one command. — [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)
- Remote hosts make browser OAuth awkward; both OpenClaw (`--callback-url` paste) and Hermes (a dedicated "OAuth over SSH" guide) document workarounds. — [OpenClaw transports](https://docs.openclaw.ai/cli/mcp/transports); [Hermes docs index](https://hermes-agent.nousresearch.com/docs/llms.txt)

### Inferences
- Since all of these agents can run shell commands and edit their own config, the lowest-friction universal instruction is a single sentence the user pastes into the agent's chat ("connect yourself to the MCP server at <URL>, then send me the sign-in link"). OpenClaw explicitly supports starting OAuth from a direct chat, and Hermes's agent can run its own CLI. This is an inference about feasibility, not a documented flow for every agent.
- The per-agent differences a hub's "connect" page must hide are small and enumerable: transport key spelling, where the config lives, the login command name, and how to register a recurring check-in. A copy-paste snippet per agent (or one self-configuring prompt) covers them.
- Server-hosted agents make loopback OAuth redirects fail; a hub should support a device-code style or "paste the URL back" fallback.

### Gaps
- No vendor documents a "connect to a third-party hub" flow as such; the table is assembled from each product's generic MCP/cron/webhook docs.
- Not verified end to end on any real agent in this research.
- Goose, Letta Code, Manus, Jules and the Chinese cloud products: steps not confirmed.

---

## 5. Across agents: the lowest common denominator, and what only some support

### Takeaway
What a hub can rely on almost everywhere is: a remote MCP server (streamable HTTP) + OAuth (with a static-token fallback) + a user-created recurring job in which the agent calls the hub. Push wake-up exists but in three incompatible shapes (OpenClaw hook token, Hermes HMAC route, Claude Code `/fire` or preview channel), so it has to be an optional accelerator, never the baseline.

### Cited Findings

#### Capability matrix (November 2026)

Legend: Yes = confirmed in vendor docs read this session; Yes* = secondary source only; ? = not confirmed; No = docs indicate absent.

| Agent | Runs where / keep-alive | Chat channels | Remote MCP (streamable HTTP) | MCP OAuth | Skills / plugins | Scheduler | Inbound wake by outside system | Drives coding agents |
|---|---|---|---|---|---|---|---|---|
| OpenClaw | User machine/server; launchd / systemd / Scheduled Task | Many (Telegram, WhatsApp, Slack, Discord, Feishu, Teams, iMessage, Signal, Matrix…) | Yes (must set `transport`; default is SSE) | Yes (`mcp login`; DCR/CIMD flow not documented on page) | Yes / Yes | `openclaw automations` (heartbeat retired) | Yes: `POST /hooks/wake`, `/hooks/agent` with bearer hook token; off by default | Sub-agents; ACP client via acpx (Claude Code, Gemini CLI, Cursor…); native Codex app-server |
| Hermes Agent | User machine/server; `hermes gateway install` | 21+ incl. Telegram, Slack, WeCom, Weixin, DingTalk, Feishu, QQ | Yes | Yes (CIMD, then DCR, then pre-registered) | Yes / Yes | Cron, 60 s tick, script gates | Yes: `POST /webhooks/<route>` with HMAC; off by default | `delegate_task`; Kanban; skills that run `claude -p` / tmux, codex, opencode |
| NanoClaw | User machine; single Node process + containers | Telegram, Discord, WhatsApp, Slack, CLI | Yes* | ? | Skills (Claude Code-style) | Yes* with script gates | ? | Is itself the Claude Agent SDK; agent swarms |
| ZeroClaw | User machine; gateway + dashboard | ? | Yes (http/sse; MCP off by default) | ? (headers documented) | ? | ? | ? | ? |
| PicoClaw | Small Linux boards | ? | Yes (`--transport http`) | ? (auth header documented) | ? | ? | ? | ? |
| IronClaw | User machine; WASM sandbox | ? | ? (config file exists) | ? | ? | ? | ? | ? |
| Goose | Desktop app + CLI; no gateway found | None found | Yes | Yes* (release notes) | Recipes / extensions | `goose schedule` (cron) | ? | Sub-agents; ACP providers (Claude, Codex) |
| Letta Code | User machine/VPS; `letta server` (outbound WebSocket) | Telegram, Slack, Discord, WhatsApp, Signal (beta, local backend) | ? | ? | ? | `letta cron` | ? | ? |
| Claude Code, local session | User machine; alive only while a session/server runs | Telegram, Discord, iMessage via Channels (preview); claude.ai app via Remote Control | Yes | Yes (DCR + CIMD) | Yes / Yes | Session-scoped and desktop scheduled tasks | Only via an allow-listed channel plugin (preview) | Native subagents and workflows |
| Claude Code, cloud scheduled task | Anthropic cloud | claude.ai, Slack | Yes, as claude.ai connectors | Yes (connector flow) | Skills from repo | Yes, minimum hourly | Yes: per-task `/fire` endpoint + bearer token (beta header) ; GitHub events | Is the coding agent |
| Codex | App on user machine; cloud tasks | ? | Yes in CLI/IDE; cloud unconfirmed | Yes* | Skills / plugins | App automations, thread "heartbeat" automations | ? | Is the coding agent |
| Devin | Cognition cloud VMs | Slack and web (Slack not re-verified here) | Yes (custom MCP, 3 transports) | Yes (DCR or pre-registered) | ? | Coordinator can schedule follow-ups for itself | ? | Coordinator + managed Devins |
| Manus | Vendor cloud | Own app | Native MCP connectors; custom unclear | ? | Skills | Scheduled Tasks 2.0 | ? | ? |
| Jules | Google cloud | Own app | ? | ? | ? | Yes (Dec 2025) | ? | Is the coding agent |
| WorkBuddy (Tencent) | Desktop app | WeCom (long connection or callback) | Connectors (MCP); custom remote unconfirmed | ? | Skills | "Automation" | ? | ? |
| ArkClaw / Kimi Claw / MaxClaw / AutoClaw | Vendor cloud (AutoClaw local) OpenClaw distributions | Feishu (ArkClaw); others ? | Presumably as OpenClaw; unconfirmed | ? | OpenClaw skills | Presumably as OpenClaw | ? | Presumably as OpenClaw |

Sources for matrix rows: OpenClaw — [getting started](https://docs.openclaw.ai/start/getting-started), [transports](https://docs.openclaw.ai/cli/mcp/transports), [webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks), [heartbeat](https://docs.openclaw.ai/gateway/heartbeat), [ACP agents](https://docs.openclaw.ai/tools/acp-agents). Hermes — [MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp), [cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron), [webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks), [index](https://hermes-agent.nousresearch.com/docs/llms.txt). NanoClaw — [releases](https://github.com/nanocoai/nanoclaw/releases). ZeroClaw — [MCP](https://docs.zeroclawlabs.ai/master/en/tools/mcp.html). PicoClaw — [MCP mirror](https://www.mintlify.com/sipeed/picoclaw/features/mcp). Goose — [ACP providers](https://block.github.io/goose/docs/guides/acp-providers), [schedule](https://www.mintlify.com/block/goose/api/cli/schedule), [AAIF blog](https://aaif.io/blog/goose-doubles-down-on-open-in-latest-two-releases). Letta — [channels](https://docs.letta.com/letta-code/channels). Claude Code — [channels](https://code.claude.com/docs/en/channels), [scheduled tasks](https://code.claude.com/docs/en/routines), [MCP](https://code.claude.com/docs/en/mcp), [Remote Control](https://code.claude.com/docs/en/remote-control). Codex — [automations](https://developers.openai.com/codex/app/automations), [MCP](https://developers.openai.com/codex/mcp.md). Devin — [MCP](https://docs.devin.ai/work-with-devin/mcp), [blog](https://cognition.com/blog/devin-can-now-manage-devins). Manus — [blog](https://www.manus.im/blog/manus-schedules). Jules — [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/jules-proactive-updates/). China — [TechNode](https://technode.com/2026/03/10/openclaw-sparks-boom-as-chinese-firms-race-into-the-ai-agent-era/), [Tencent Cloud](https://cloud.tencent.com/document/product/1831/134441), [CloudBase](https://docs.cloudbase.net/en/ai/cloudbase-ai-toolkit/ide-setup/workbuddy).

#### Features only some agents support
- **Long-poll inside MCP**: OpenClaw's own MCP server exposes an `events_wait` tool, i.e. the "block until something happens" pattern is already familiar in this ecosystem. — [OpenClaw MCP CLI](https://docs.openclaw.ai/cli/mcp)
- **Push into a live session**: Claude Code channels (`claude/channel` capability, allowlist during preview). — [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- **Server-initiated MCP notifications**: Claude Code honours `list_changed`; PicoClaw's `sse` option enables a standalone listener for server-initiated notifications. — [Claude Code MCP](https://code.claude.com/docs/en/mcp); [PicoClaw MCP mirror](https://www.mintlify.com/sipeed/picoclaw/features/mcp)
- **Zero-token polling gates**: Hermes `--script` with `{"wakeAgent": false}`; NanoClaw script gates. — [Hermes cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron); [NanoClaw releases](https://github.com/nanocoai/nanoclaw/releases)
- **Result delivery to the user's chat by the agent itself**: OpenClaw (`/hooks/agent` with `channel` + `to`; cron delivery) and Hermes (`deliver: telegram`, cron targets). — [OpenClaw webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks); [Hermes webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks)
- **Untrusted-input handling on wake**: Claude Code wraps fire text as untrusted data; OpenClaw says wake text is a system event and advises a restricted agent for untrusted input. — [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines); [OpenClaw webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks)

### Inferences

What a hub must offer so that connecting any resident agent takes the same few steps:

1. **One remote MCP endpoint over streamable HTTP**, with an SSE fallback (OpenClaw's default for a bare URL) and stdio not required.
2. **An OAuth authorisation server that accepts CIMD and DCR**, with scopes simple enough to approve in one screen, plus (a) a personal access token usable as a static `Authorization: Bearer` header for agents with weak OAuth, and (b) a paste-back/device-style completion for agents on headless servers.
3. **A pull-first work protocol expressed as MCP tools**: "what is waiting for me", "claim", "report/complete", "ask the human". The agent's own scheduler calls it; the hub must tolerate intervals from 1 minute (Hermes) to 1 hour (Claude Code cloud) and long silences.
4. **An optional cheap check** (a plain HTTP "anything pending?" endpoint) so script-gated agents can poll frequently at zero token cost.
5. **Optional outbound wake adapters**, each a stored URL + secret the user pastes into the hub: OpenClaw hook (`Bearer` token, `/hooks/wake`), Hermes route (HMAC-signed POST), Claude Code scheduled-task `/fire` (bearer token + beta header). All three accept a short text payload, so one "send a nudge" abstraction with three signers is sufficient. The nudge should carry only "go check the hub", not instructions, because every vendor treats wake text as either system-trusted or explicitly untrusted.
6. **A per-agent "connect" recipe** that differs only in the command line (see section 4), ideally replaced by one prompt the user pastes into the agent's chat.
7. **A skill/instruction document served by the hub itself** (via MCP prompts/resources or a SKILL.md) so that behaviour after connection is identical regardless of which agent connected; both OpenClaw-family agents and Hermes consume SKILL.md-style skills.

Things a hub should not depend on: a public inbound URL on the user's machine (both OpenClaw and Hermes recommend loopback/tailnet), long-lived MCP subscriptions, channel plugins, or the agent's ability to spawn coding agents itself.

### Gaps
- No public source states a cross-agent "lowest common denominator"; the synthesis above is mine.
- MCP elicitation and server-initiated requests: support confirmed only for Claude Code (interactive sessions) and as a config key in Hermes; unknown elsewhere.
- Whether cloud-hosted Chinese products allow outbound MCP to an arbitrary user URL (network allowlists) is unknown.

---

## 6. Product patterns from "manager agent + worker agents" designs (2025–2026) that concern user experience

### Takeaway
Published designs converge on a hierarchy — one coordinator the human talks to, workers with clean contexts that never talk to each other — and on the human managing exceptions rather than reading conversations. They diverge on visibility: Devin and OpenClaw let the human open a worker's session, Hermes uses a board with a per-task comment thread, and all of them push completion/blocked events back into the chat where the request started.

### Cited Findings

**One conversation, a coordinator in front**
- Devin (19 March 2026): the user gives one task to the main session, which acts as coordinator; it scopes pieces, assigns them to managed Devins, monitors progress, resolves conflicts and compiles results. Each managed Devin still has its own session link the user can open or message directly. — [Cognition blog](https://cognition.com/blog/devin-can-now-manage-devins)
- Anthropic's research system (13 June 2025, older): a lead agent plans, spawns subagents in parallel, and synthesises; each subagent needs "an objective, an output format, guidance on the tools and sources to use, and clear task boundaries" — vague briefs produced duplicated work and gaps. — [Anthropic engineering](https://www.anthropic.com/engineering/multi-agent-research-system)
- Cursor (long-running autonomous coding): flat peer coordination through a shared file was brittle ("agents could fail while holding locks"); the fix was planners that create tasks (and can spawn sub-planners) and workers that "don't coordinate with other workers"; "the best system is often simpler than you'd expect"; prompts mattered more than harness. — [Cursor blog](https://cursor.com/blog/scaling-agents)

**What gets escalated to the human**
- Hermes Kanban: a worker ends with `kanban_complete`, `kanban_request_review`, or `kanban_block(reason=...)`; kind `needs_input` surfaces the task to a human, who answers by commenting on the task thread and unblocking. Repeated same-cause blocks escalate to `triage`; after `kanban.failure_limit` consecutive spawn failures the dispatcher auto-blocks. A worker that exits cleanly while still `running` is logged as a `protocol_violation`. — [Hermes Kanban](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban)
- Claude Code: when a session hits a permission prompt while the user is away it pauses; channels that declare permission relay forward the prompt so the user approves or denies from chat; "anyone who can reply through the channel can approve or deny tool use". OpenClaw's MCP server likewise exposes `permissions_respond`. — [Claude Code channels](https://code.claude.com/docs/en/channels); [OpenClaw MCP CLI](https://docs.openclaw.ai/cli/mcp)
- A three-tier oversight proposal: the supervisor acts alone on non-destructive, reversible actions; irreversible, high-impact changes go to a human with a deadline and a fallback, backed by an append-only audit log. (Independent article, not a harness team.) — [Towards Data Science](https://towardsdatascience.com/how-to-oversee-ai-agents-at-scale-with-a-three-tier-architecture/)
- Opinion piece: showing several agent chats side by side does not create collaboration; "a person who has to read every agent conversation and coordinate every handoff becomes the bottleneck"; the human should manage exceptions. (Low-authority source.) — [Programming Insider](https://programminginsider.com/why-ai-workforces-need-ai-managers-communication-layers-and-human-escalation/)

**How the human sees what workers are doing**
- OpenClaw Control UI: a "Subagents" view from the parent conversation lists child runs under Running and Finished; selecting one opens a view-only transcript beside the parent; Stop is available; sub-agents "announce" results back to the requester chat by default. "The transcript adds no separate inline task tracker." — [OpenClaw sub-agents](https://docs.openclaw.ai/tools/subagents)
- Hermes Kanban: states `triage | todo | ready | running | blocked | review | done | archived`; a live dashboard (WebSocket) with drag-and-drop, a side drawer, dependency editor and comment thread; tasks created from a chat auto-subscribe that chat to `completed` and `blocked` events, in a `notify+wake` mode so the receiving agent also takes a turn. — [Hermes Kanban](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban)
- Hermes distinguishes two delegation weights: `delegate_task` is "a function call" that blocks and is anonymous; Kanban is a durable queue with named profiles, human intervention at any point and an audit trail. — [Hermes Kanban](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban)
- Devin: the coordinator tracks each child's compute (ACU) consumption and reads children's full trajectories to improve the next split. — [Cognition blog](https://cognition.com/blog/devin-can-now-manage-devins)
- Claude Code Remote Control: on connecting, the device shows subagents and workflows already running in the background and can stop them. Cloud scheduled-task runs each produce a session URL and a run list with status. — [Claude Code Remote Control](https://code.claude.com/docs/en/remote-control); [Claude Code scheduled tasks](https://code.claude.com/docs/en/routines)
- Goose: a view-only subagent session link in the UI. — [goose changelog aggregator](https://www.gradually.ai/changelogs/goose/)

**Costs and limits to design around**
- Agents use about 4x the tokens of chat and multi-agent systems about 15x; suited to high-value parallelisable work. A synchronous lead "can't steer subagents" and one slow subagent blocks the whole system; subagents should write outputs to an external store and pass lightweight references back. — [Anthropic engineering](https://www.anthropic.com/engineering/multi-agent-research-system)
- Across 180 configurations, multi-agent setups helped on parallelisable tasks and hurt on sequential ones; independent agents without cross-checking amplified errors 17.2x. — [Google Research](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)
- Cursor still reports agents that occasionally run far too long and need periodic fresh starts. — [Cursor blog](https://cursor.com/blog/scaling-agents)

### Inferences
- The recurring UX contract is three verbs for a worker (done / please review / blocked-needs-input) and one place for the human to answer (a thread on the task, mirrored into the chat where the request started). A hub can standardise exactly this and let any resident agent be the mouthpiece.
- Visibility is layered in every product that shipped one: a short status line in the main chat, a list of workers with state, and an optional read-only drill-down into a worker's transcript. Nobody shows worker transcripts inline in the manager chat.
- Notification that also wakes the manager (Hermes `notify+wake`) is the pattern that makes a resident agent a real "front desk": the hub event both informs the human and gives the agent a turn to decide what to do next.
- Results should be handed back as references to something stored in the hub, not pasted through the manager's context (Anthropic's "lightweight references").

### Gaps
- I did not find a 2026 write-up from a harness team that addresses all three UX questions (one chat window, escalation rules, worker visibility) together; the above is assembled from separate posts and product docs.
- Cognition's post does not describe escalation to the user; Anthropic's does not describe user-facing progress display; Cursor's does not mention the human at all.
- No quantitative evidence found on which visibility design users prefer.
- Chinese products' manager/worker UX (for example WorkBuddy multi-agent features) was not found in public documentation.

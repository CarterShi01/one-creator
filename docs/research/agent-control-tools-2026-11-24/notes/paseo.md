# Paseo (getpaseo/paseo, paseo.sh) — product fact sheet, state as of 24 Nov 2026

> ⚠️ 历史调研档：这是 2026-11-24 的外部产品事实快照，不是 OC 的现行架构或选型权威；现状以 `docs/design/` 和当前源码为准。

Scope note: this is the coding-agent tool at github.com/getpaseo/paseo and paseo.sh, not the Polkadot "Paseo" testnet or other products of that name. Most facts come from the official site, docs and README fetched on 24 Nov 2026 (page content was read through a summarising fetch tool, so wording is close paraphrase unless in quotation marks). Community-sentiment evidence is thin and partly second-hand; this is flagged where it applies.

## 1. What is Paseo exactly: components, positioning, licence, maturity, adoption

### Takeaway
Paseo is an open-source (Apache-2.0), self-hosted "agentic development environment": a long-running daemon on the user's machine owns agents, worktrees and terminals, and interchangeable clients (Electron desktop, native iOS/Android, web, CLI, TypeScript SDK) attach to it. It is pre-1.0 (v0.17.4, 23 Nov 2026), ships several releases a week, is built by one maintainer, and shows ~24.8k GitHub stars with a ~1,000-issue backlog.

### Cited Findings
- Repo description: "Orchestrate multiple coding agents from desktop and mobile"; README tagline "One interface for Claude Code, Codex, Copilot, OpenCode, Pi, Antigravity, and Muse Code agents." — [GitHub repo](https://github.com/getpaseo/paseo)
- Site headline: "The agentic development environment", subhead "Run many coding agents at once, on any machine." — [paseo.sh](https://paseo.sh)
- Positioning has moved from "remote control for agents" to a full IDE replacement: conversation, editor, terminal, diffs, pull requests and a built-in browser in arrangeable split panes. — [Why Paseo](https://paseo.sh/docs/why)
- Architecture sentence the docs lean on: "The daemon owns the running agents and workspaces." Desktop, mobile, web and CLI connect to that same environment, which can sit on a server. — [Why Paseo](https://paseo.sh/docs/why)
- Security docs compare the design to Docker: daemon on the machine that executes agents, clients connect to it. — [Security docs](https://paseo.sh/docs/security)
- Monorepo packages: `packages/server` (daemon: agent orchestration, WebSocket API, MCP server), `packages/app` (Expo client for iOS, Android, web), `packages/cli`, `packages/desktop` (Electron), `packages/relay` (relay transport + encryption), `packages/website`. — [GitHub repo](https://github.com/getpaseo/paseo)
- Related repos: `getpaseo/paseo-relay` (the official relay, written in Elixir) and `paseo-vscode` (VS Code extension). — [GitHub repo](https://github.com/getpaseo/paseo)
- Mobile is positioned as the full app, not a companion: native iOS/Android with "full feature parity with desktop". — [paseo.sh](https://paseo.sh)
- Platforms: macOS, Windows, Linux (.deb, .rpm, AppImage), iOS (App Store), Android (Google Play), web app at app.paseo.sh, Docker image, npm `@getpaseo/cli`. — [paseo.sh](https://paseo.sh); [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- Licence: Apache-2.0 per the repo page, the site and the "Why" doc. — [GitHub repo](https://github.com/getpaseo/paseo); [Why Paseo](https://paseo.sh/docs/why)
- Licence history conflict: an April 2026 comparison lists Paseo as AGPL-3.0, and a comparison site says it moved from AGPL-3.0 to Apache 2.0; the changelog records clean-up of stale metadata (Nix packages reporting AGPL instead of Apache-2.0 fixed in 0.13.0; npm packages now declare Apache-2.0 in 0.16.0). — [Happy vs Paseo gist, Apr 2026](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5); [agentastic alternatives page](https://www.agentastic.dev/alternatives/paseo); [Changelog](https://paseo.sh/changelog)
- Adoption signals on 24 Nov 2026: 24.8k stars, 3.1k forks, ~1k open issues, ~1.2k open pull requests, 6,777 commits on main. — [GitHub repo](https://github.com/getpaseo/paseo)
- A reviewer's snapshots: 23,782 stars on 11 Nov 2026 and 24,739 on 23 Nov 2026 (+526 in 7 days); 973 open issues; repository created 13 Oct 2025. — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- README claim: built by one person, "used by tens of thousands of developers daily" (self-reported, not independently verified). — [GitHub repo](https://github.com/getpaseo/paseo)
- Maintainer is Mohamed Boudra; he said on Hacker News the project began in September 2025 as a push-to-talk voice interface for Claude Code and that he built it because he kept SSHing into tmux from his phone on walks (both reported second-hand). — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [search summary of HN coverage](https://rywalker.com/research/paseo)
- Business model: free; no investors; funded by sponsorships (GitHub Sponsors, Open Collective, Buy Me a Coffee, company sponsors) and Paseo Hub. One listed sponsor: Hoplite. — [paseo.sh](https://paseo.sh)
- Privacy stance: no telemetry, no tracking, no forced login / no required Paseo account. — [paseo.sh](https://paseo.sh); [Why Paseo](https://paseo.sh/docs/why)
- Release cadence: 17 releases between 19 Oct (0.12.0) and 23 Nov 2026 (0.17.4), many of them fix-only point releases a day apart. — [Changelog](https://paseo.sh/changelog)
- README is localised in Simplified Chinese, Japanese and Korean. — [GitHub repo](https://github.com/getpaseo/paseo)

### Inferences
- The licence was very likely AGPL-3.0 in spring 2026 and Apache-2.0 by autumn 2026; the exact switch date was not found.
- The open-PR count (~1.2k) exceeding what one maintainer can review suggests heavy community/agent-generated contribution pressure and is a maturity risk, not only an adoption signal.

### Gaps
- Exact date and rationale of the AGPL to Apache-2.0 change: not found in a primary source.
- Download or active-user numbers beyond the README's self-claim: none published.
- First public release date/version: changelog was only read back to 0.12.0 (19 Oct 2026); earlier history not read.

## 2. Supported agents and how Paseo connects to each

### Takeaway
Paseo ships no agent of its own. It drives CLIs the user has already installed and signed in to on the daemon host, through about ten "native" integrations (vendor SDK / official CLI) plus a generic Agent Client Protocol adapter that covers a catalogue of 30–40 more. It reuses the existing login, never stores provider keys, and new providers are added by a few lines of JSON, a Settings button, or a plugin.

### Cited Findings
- Definition: a provider is "the contract between Paseo and one external agent CLI" (how to launch it, stream output, send input back, which modes it supports); "The actual binary lives on your machine and runs as a normal subprocess." — [Providers docs](https://paseo.sh/docs/providers)
- Native integrations: Antigravity, Claude Code, Codex, fx, GitHub Copilot, Hoplite, Muse Code, Oh My Pi (OMP), OpenCode, Pi. — [Providers docs](https://paseo.sh/docs/providers)
- The site FAQ gives a slightly different "custom implementation" list (Claude, Codex, OpenCode, Pi, OMP, Antigravity, Muse Code) and says others are supported via ACP; the supported-providers index labels Antigravity as ACP. The native/ACP boundary is therefore not fully consistent across pages. — [paseo.sh](https://paseo.sh); [Supported providers](https://paseo.sh/docs/supported-providers)
- ACP: other agents run "through a generic adapter" speaking the Agent Client Protocol; catalogue includes Cursor, Gemini CLI, Hermes, Kimi, Qwen Code, Amp, goose, Grok, Kiro CLI, Cline, Junie, Factory Droid, Mistral Vibe and others. — [Providers docs](https://paseo.sh/docs/providers); [Agents page](https://paseo.sh/agents)
- Count conflict: the home page says the named agents "+35 more"; the /agents page lists 43 names; a third-party guide says 39. — [paseo.sh](https://paseo.sh); [Agents page](https://paseo.sh/agents); [codepick guide](https://codepick.dev/en/guides/paseo-remote-agent-orchestrator/)
- Claude Code: "Paseo runs Claude Code through the official `claude` CLI and the Claude Agent SDK." It "uses your local installation and existing Claude account"; usage "counts against your normal Claude plan limits" and "does not require a separate pool of Agent SDK credits." — [Claude Code provider page](https://paseo.sh/docs/supported-providers/claude-code)
- Login expiry behaviour: sign in again in the Claude CLI and start a new Paseo session; "Running sessions keep the authentication they started with." — [Claude Code provider page](https://paseo.sh/docs/supported-providers/claude-code)
- Source-level detail (April 2026, third party, may be stale): `claude-agent.ts` on the Anthropic Agent SDK, `codex-app-server-agent.ts` on the Codex app-server, `opencode-agent.ts` on the OpenCode SDK, giving structured events (`tool_call`, `permission_request`) instead of terminal scraping; agent lifecycle initializing → idle → running → error → closed. — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- Credentials: "Paseo never stores or transmits provider API keys"; it wraps agent CLIs and each provider handles its own auth. — [Security docs](https://paseo.sh/docs/security)
- Maintainer statement (quoted by a reviewer): Paseo "does not call inference APIs directly or extract your OAuth tokens." The site FAQ on "Can I get banned?" says it uses official integrations and follows provider terms. — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [paseo.sh](https://paseo.sh)
- The user's set-up carries over: "Your subscriptions, config, skills, and MCP servers stay intact." — [Providers docs](https://paseo.sh/docs/providers)
- Discovery: most native providers appear automatically once the CLI is installed and signed in; some (fx, Hoplite) are added from Settings; Oh My Pi is off by default. — [Supported providers](https://paseo.sh/docs/supported-providers)
- Adding a catalogue ACP agent in the UI: Settings → Hosts → your host → Providers → "+ Provider" → Add. If the CLI is missing the provider page shows "Not installed" and an Install button opens instructions. Agents launched through `npx`/`uvx` need only that tool. — [Supported providers](https://paseo.sh/docs/supported-providers)
- Adding any ACP agent by config: in `~/.paseo/config.json` under `agents.providers`, an entry with `"extends": "acp"`, a `label` and a `command` (example `["gemini", "--acp"]`); Paseo spawns the process, sends an `initialize` JSON-RPC request, and the agent reports capabilities, modes and models at runtime. Apply with `paseo reload`, no daemon restart. — [Custom providers](https://paseo.sh/docs/custom-providers)
- Same mechanism also: point a native provider at another endpoint (`"extends": "claude"` + `ANTHROPIC_BASE_URL`; documented recipes for Z.AI GLM and Alibaba Qwen coding plans), create multiple profiles of one provider (e.g. "Claude (Work)" / "Claude (Personal)"), override the binary, or disable a provider (`"enabled": false`). — [Custom providers](https://paseo.sh/docs/custom-providers)
- Third route: plugins can add coding agents as providers (`paseo plugin add owner/slug`). — [GitHub repo](https://github.com/getpaseo/paseo); [Agents page](https://paseo.sh/agents)
- In-app provider updates and quota forecasts were added in 0.17.1 (21 Nov 2026); a 30-minute background model-list refresh and sidebar usage shown by default in 0.17.2. — [Changelog](https://paseo.sh/changelog)
- Escape hatch: the user can run plain `claude` in Paseo's built-in terminal (desktop, web, mobile) for the standard CLI experience. — [Claude Code provider page](https://paseo.sh/docs/supported-providers/claude-code)
- MCP is used in the other direction too: the daemon runs its own MCP server whose tools can be injected into agents (see section 6). — [MCP reference](https://paseo.sh/docs/mcp)
- Provider gaps reported by a reviewer: Antigravity runs with `--dangerously-skip-permissions`, lacks Paseo MCP tools and steering, and loses its transcript after a daemon restart (0.17.1 later added Antigravity approvals and history). — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [Changelog](https://paseo.sh/changelog)

### Inferences
- The integration ladder is: vendor SDK / app-server where one exists (richest: structured permissions, modes, steering) → generic ACP over stdio → plugin. ACP is what lets one person claim 40-odd agents.
- "Reuse the login that already works in the terminal" removes an entire onboarding step (no key entry, no OAuth inside Paseo) and is also the project's defence against provider-ban worries.

### Gaps
- Per-provider transport for Codex, Copilot, OpenCode, Pi, Muse Code in Nov 2026 is not stated in the docs pages read; the SDK/app-server detail comes from an April 2026 third-party reading of the source.
- How exactly Paseo detects installed CLIs and login state (PATH probing, version checks) is not documented in the pages read.

## 3. The daemon model: install, keep running, what it owns, session survival

### Takeaway
The daemon is the product's centre of gravity: it starts and supervises agent processes, owns workspaces/worktrees, terminals, transcripts, schedules and the MCP server, and clients are stateless views. Desktop bundles and auto-starts it; headless hosts get it from npm or Docker. Agents surviving a closed client follows from this design; survival across daemon restarts is newer and partly opt-in.

### Cited Findings
- Desktop app "bundles its own daemon and starts it automatically"; no separate install. — [Getting started](https://paseo.sh/docs)
- Headless: `npm install -g @getpaseo/cli`, then `paseo` starts the daemon locally. Docker: `ghcr.io/getpaseo/paseo:latest` on port 6767 with `PASEO_PASSWORD` and volumes for `/home/paseo` and `/workspace`; the image serves the web UI but contains no agent CLIs. — [Getting started](https://paseo.sh/docs)
- Daemon management commands seen in docs: `paseo daemon status`, `paseo daemon restart`, `paseo daemon pair`, `paseo daemon run` (foreground; replaced the older `start --foreground`), `paseo reload` (re-read config without restart). — [Connectivity](https://paseo.sh/docs/connectivity); [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- Default bind `127.0.0.1:6767` (localhost only); a Unix-socket mode exists for CLI-only use. — [Security docs](https://paseo.sh/docs/security)
- State lives under `PASEO_HOME`, default `~/.paseo` (config.json, daemon keypair, local speech models). — [Getting started](https://paseo.sh/docs); [Security docs](https://paseo.sh/docs/security); [Voice docs](https://paseo.sh/docs/voice)
- April 2026 source reading: local JSON files `agents/{cwd-hash}/{agent-id}.json` (state + timeline), `projects.json`, `workspaces.json`, `daemon.log`; timeline capped at 200 events per agent with compaction (may have changed since). — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- What the daemon does: starts and supervises agent processes, manages worktrees, terminals and transcript history, exposes a WebSocket API and an MCP server. — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- Workspace model: "Workspaces decide where work happens; agent parentage decides who owns the work"; "The worktree remains an implementation detail of the workspace lifecycle." Workspaces can be local or worktree-isolated, branched off a base, a branch or a pull request. — [MCP reference](https://paseo.sh/docs/mcp)
- Git is optional; worktrees are optional. — [paseo.sh](https://paseo.sh)
- Survival across daemon restart: 0.15.0 (3 Nov 2026) made terminals survive daemon restarts and added opt-in agent recovery. — [Changelog](https://paseo.sh/changelog)
- Background workspaces (0.12.0), background tasks/agents (0.16.0), "undo workspace archive" (0.16.0). — [Changelog](https://paseo.sh/changelog)
- Multiple daemons: one client can hold several hosts (Settings → Add host); CLI can target another host with `--host`; 0.13.0 added "connected hosts" so agents can delegate work to other machines. — [Connectivity](https://paseo.sh/docs/connectivity); [GitHub repo](https://github.com/getpaseo/paseo); [Changelog](https://paseo.sh/changelog)
- Client fan-out: events are broadcast to all subscribed clients, so desktop and phone show the same live session. — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- Programmatic access to the same daemon: `@getpaseo/client` TypeScript SDK (`createPaseoClient`, create agent with provider/config/cwd/prompt, `waitForFinish()`), and CLI verbs modelled on Docker: `paseo run`, `ls`, `attach`, `send`, `logs`, `usage`, with `--output-schema` for typed results. — [GitHub repo](https://github.com/getpaseo/paseo); [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)

### Inferences
- Because the daemon, not the window, owns the agent process, closing the laptop lid on the client side or killing the phone app does not stop work; the phone simply re-attaches. This is the single design choice that makes "any device" cheap to deliver.
- Desktop users never learn the word "daemon" unless they open Settings → your host; the concept is presented as a "host".

### Gaps
- Whether the daemon is registered as an OS service (launchd/systemd/Windows service) or only lives while the desktop app / terminal session is open: the Getting-started page does not say, and no other source read confirms it.
- What happens to running agents when the desktop app quits (daemon kept alive or stopped): not documented in pages read.
- Resource footprint: the project publishes no performance figures. — noted by [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)

## 4. Device pairing and remote access

### Takeaway
Pairing a phone is three taps on desktop plus one scan: Settings → your host → Pair a device → Enable relay → scan QR (or paste a link). The relay is opt-in, end-to-end encrypted, designed to be untrusted and open source; alternatives are direct TCP, Tailscale/VPN, SSH tunnel, or self-hosted web UI. No Paseo account exists anywhere in the flow.

### Cited Findings
- Desktop pairing steps: (1) Settings → your host → Pair a device; (2) select Enable relay; (3) scan the QR code in the phone app, or copy the pairing link and paste it into the phone app. — [Connectivity](https://paseo.sh/docs/connectivity)
- CLI pairing: `paseo daemon pair`, confirm the relay prompt, a QR code and pairing link are printed in the terminal; phone scans or uses "Paste pairing link". On first `paseo` run the CLI asks the same question. `--relay` opts in non-interactively. — [Connectivity](https://paseo.sh/docs/connectivity); [Getting started](https://paseo.sh/docs); [Security docs](https://paseo.sh/docs/security)
- "Relay is disabled until you enable it"; it "works without Tailscale, port forwarding, or network configuration". The daemon connects outbound, so no open ports. — [Connectivity](https://paseo.sh/docs/connectivity); [Security docs](https://paseo.sh/docs/security)
- Crypto per official docs: daemon holds a persistent ECDH keypair at `$PASEO_HOME/daemon-keypair.json`; the QR/link carries the daemon's public key; the phone sends its public key; "The daemon will not accept any commands until this handshake completes"; Curve25519 + NaCl `box` (XSalsa20-Poly1305). — [Security docs](https://paseo.sh/docs/security)
- Conflict: an April 2026 third-party write-up describes ECDH + AES-256-GCM. The official security page (Nov 2026) is taken as authoritative. — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- Relay trust model: it "is designed to be untrusted"; "The relay sees only: IP addresses, timing, message sizes, and session IDs." It cannot send commands, read, forge or replay. — [Security docs](https://paseo.sh/docs/security)
- The pairing offer is the trust anchor: "Treat it like a password, don't share it publicly." Anyone with it can connect unless a daemon password is also set. — [Security docs](https://paseo.sh/docs/security)
- Optional daemon password: bcrypt hash in config.json; required on HTTP and WebSocket; relay clients send it inside the encrypted channel. "Password auth protects access, not confidentiality." — [Security docs](https://paseo.sh/docs/security)
- Relay is open source (`getpaseo/paseo-relay`, Elixir, "distributed relay"). — [GitHub repo](https://github.com/getpaseo/paseo); [Security docs](https://paseo.sh/docs/security)
- Tailscale direct path is five steps and involves editing `daemon.listen` in `~/.paseo/config.json`, restarting the daemon, then on the phone Settings → Add host → Direct connection (Host, Port 6767, Use SSL off). — [Connectivity](https://paseo.sh/docs/connectivity)
- Hosts merge: "If the host was already paired through the relay, Paseo adds the direct connection to the same host." — [Connectivity](https://paseo.sh/docs/connectivity)
- SSH transport: Desktop Settings → Add host → Remote SSH with an `ssh://user@host` destination; uses the local OpenSSH client and keys; it "does not install, start, or configure Paseo on the remote host". — [Connectivity](https://paseo.sh/docs/connectivity)
- Self-hosted web UI: the daemon can serve the browser app itself (Docker default at `http://localhost:6767`); hosted web app is app.paseo.sh. — [Getting started](https://paseo.sh/docs); [paseo.sh](https://paseo.sh)
- Other documented options: user's own tunnel (Cloudflare Tunnel) or direct port exposure; DNS-rebinding protection via a `Host`-header allowlist (`daemon.hostnames`). — [paseo.sh](https://paseo.sh); [Security docs](https://paseo.sh/docs/security)
- An April 2026 issue (#416, among the most-reacted open issues) proposes per-device key auth, one-time pairing secrets, a simple TCP relay and client-editable daemon config. — [GitHub issues API](https://api.github.com/search/issues?q=repo:getpaseo/paseo+is:issue+is:open&sort=reactions&order=desc&per_page=30)

### Inferences
- User effort for the happy path: install phone app, three clicks on desktop, one scan. No account, no port, no network knowledge. The more secure/advanced paths (Tailscale, SSH) are deliberately left as config-file work.
- The pairing artefact is a reusable bearer secret (daemon public key), not a one-time code; issue #416 suggests per-device revocation and one-time pairing are still requested rather than shipped. This is unconfirmed for Nov 2026.
- Asking for consent before enabling the relay (rather than default-on) is a trust signal aimed at self-hosters, at the cost of one extra click.

### Gaps
- Default hosted relay hostname and any usage limits: not stated in pages read.
- Step-by-step instructions for self-hosting the relay: not on the security or connectivity page; only the repo link is given.
- Whether paired devices can be listed and revoked individually in the UI: not confirmed.

## 5. First-run flow, install to first agent message

### Takeaway
On desktop the documented flow is "download, open, you're done": the bundled daemon starts, already-installed agent CLIs are detected with their existing logins, and the user picks a provider and types. The only hard prerequisite is one working agent CLI; `gh` is recommended.

### Cited Findings
- Prerequisite 1: at least one provider CLI installed and working with the user's credentials ("Paseo manages other agents and doesn't ship one"). Prerequisite 2 (recommended): GitHub CLI `gh` installed and authenticated, used for PR-aware worktrees and some orchestration features. — [Getting started](https://paseo.sh/docs)
- Desktop path as documented: (1) download from paseo.sh/download or GitHub Releases; (2) open the app, "Open it and you're done"; a brief startup screen appears on first launch while the bundled daemon starts; (3) optional: Settings → your host → Pair Device for the phone. — [Getting started](https://paseo.sh/docs)
- For Claude: install the Claude Code CLI on the daemon host, run `claude` once in a terminal and sign in, then choose Claude when starting an agent; it is "built into Paseo and enabled by default". — [Claude Code provider page](https://paseo.sh/docs/supported-providers/claude-code)
- Missing CLI handling: provider page shows "Not installed" with an Install button that opens instructions. — [Supported providers](https://paseo.sh/docs/supported-providers)
- Server path: `npm install -g @getpaseo/cli` → `paseo` → answer the relay question → scan QR from phone, or first message straight from the shell: `paseo run --provider claude/opus-4.6 "implement user authentication"`. — [GitHub repo](https://github.com/getpaseo/paseo)
- A dedicated "First-run setup" was added in 0.15.2 (5 Nov 2026), together with a theme tile grid. — [Changelog](https://paseo.sh/changelog)
- Composer affordances visible in the site's product mock: `@files` tagging, `/commands` and `/skills`, model selection, commit and diff stats. — [paseo.sh](https://paseo.sh)
- Agent profiles: provider + model + thinking level + mode + feature settings saved together and selectable in one click when creating an agent. — [Orchestration docs](https://paseo.sh/docs/orchestration)

### Inferences
- Counted steps, desktop, for a user who already uses Claude Code or Codex in a terminal: download → open → pick project folder/provider → type message. Roughly 3–4 actions, zero credentials entered into Paseo.
- For a user with no agent CLI, Paseo does not close the gap itself; it links out to install instructions, so first-run for true beginners depends on the vendor's own install/login.

### Gaps
- The exact screens of the 0.15.2 first-run setup (what it asks, in which order) are not described in the pages read; no screenshots or walkthrough were found.
- Whether opening a project requires choosing a folder first, and how the workspace picker behaves on mobile, was not confirmed.

## 6. Multi-agent features: parallel work, agent-to-agent, skills, schedules, voice, notifications, approvals

### Takeaway
Paseo's differentiator is that orchestration is exposed to the agents themselves: the daemon's MCP server lets any agent create workspaces, launch and prompt agents on other providers, set schedules and heartbeats, and even answer permission requests. Around that sit worktree-per-task parallelism, cron schedules, local-first voice, and a Hub layer for event triggers.

### Cited Findings
- Parallel work: each independent task gets its own git worktree and branch; several agents run at once, each possibly on a different provider/model; the user reviews each diff and chooses what to merge. — [Why Paseo](https://paseo.sh/docs/why)
- Worktree extras: setup hooks, per-worktree dev-server hostnames, workspace scripts with health metadata, using existing worktrees (0.17.1), PR/MR watching (0.17.1). — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [MCP reference](https://paseo.sh/docs/mcp); [Changelog](https://paseo.sh/changelog)
- Agent-to-agent: agents can "launch other agents using any provider and model configured on the host", send prompts to other agents by ID, check progress, stop tasks, collect results. — [Orchestration docs](https://paseo.sh/docs/orchestration)
- Off by default: "Tool injection is off by default"; enabled via Settings → your host → Agents → "Enable Paseo tools" (`daemon.mcp.injectIntoAgents`, default false). Tools are delivered through the provider's native tool interface or MCP. — [Orchestration docs](https://paseo.sh/docs/orchestration); [MCP reference](https://paseo.sh/docs/mcp)
- MCP tool catalogue: agents (`create_agent`, `send_agent_prompt`, `get_agent_status`, `list_agents`, `cancel_agent`, `archive_agent`, `kill_agent`, `update_agent`, `get_agent_activity`, `set_agent_mode`); workspaces (`create_workspace`, `list_workspaces`, `rename_workspace`, `archive_workspace`); scripts; terminals (`create_terminal`, `capture_terminal`, `send_terminal_keys`, ...); schedules (`create_schedule` ... `delete_schedule`); `create_heartbeat` / `delete_heartbeat`; `list_profiles`; `list_providers`, `list_models`, `inspect_provider`; permissions (`list_pending_permissions`, `respond_to_permission`); opt-in browser tools; `speak`. — [MCP reference](https://paseo.sh/docs/mcp)
- Parent/child UX: "Your main agent receives a notification when the worker finishes, and you can keep talking while it works." Workers appear in a "Subagents" track near the composer. From the CLI, `paseo run --provider codex --no-wait "..."` inside a Paseo agent creates a subagent in the same workspace. — [Orchestration docs](https://paseo.sh/docs/orchestration)
- "Paseo agents receive finish, error, and permission notifications by default; set `notifyOnFinish: false` to disable them." — [MCP reference](https://paseo.sh/docs/mcp)
- Recent refinements: finish notifications reach the parent as one message (0.13.0); messages from other agents wait for the current turn by default (0.17.1); agents can steer running turns (0.17.2). — [Changelog](https://paseo.sh/changelog)
- Agent profiles carry "when to use" notes so an orchestrating agent can pick a profile for UI work, planning or independent review. — [Orchestration docs](https://paseo.sh/docs/orchestration)
- Orchestration skills, installed with `npx skills add getpaseo/paseo`: `/paseo-handoff` (e.g. plan with Claude, implement with Codex), `/paseo-advisor` (one agent gives a second opinion without doing the work), `/paseo-committee` (two contrasting agents do root-cause analysis and produce a plan). — [GitHub repo](https://github.com/getpaseo/paseo)
- Schedules: "A schedule starts a new agent for you on a cron cadence", each run with its own repo and agent settings; created in the Schedules view, by asking an agent in chat, by `paseo schedule create`, or over MCP; CLI presets like `5m`/`1h` compile to cron; "Archive on finish" on by default. — [Schedules docs](https://paseo.sh/docs/schedules)
- Heartbeats (the "loop" primitive): "send a recurring prompt back into one existing agent so it can reassess and continue the same conversation"; ephemeral, created/deleted over MCP. Added in 0.17.1. Claude's own session crons and `/loop` wake-ups are also preserved (0.16.0 fix). — [Schedules docs](https://paseo.sh/docs/schedules); [Changelog](https://paseo.sh/changelog)
- Paseo Hub (layer above daemons): external events from GitHub, Linear, Slack, Discord, schedules and inbound webhooks start agents on the user's own daemons "with your existing subscriptions, models, and skills"; triggers are YAML files in `.paseo/triggers/` (`paseo hub init`, `paseo hub deploy`) or edited in the browser; shared Activity history for a team; hosted free account at hub.paseo.sh "with no card and no expiry", or self-hosted via `npx @getpaseo/hub`. — [Hub docs](https://paseo.sh/docs/hub)
- Voice: dictation is on by default; voice mode (spoken conversation) is opt-in since 0.14.0. Local-first: default STT `parakeet-tdt-0.6b-v2-int8`, TTS `kokoro-en-v0_19`, ONNX on CPU, models downloaded into `$PASEO_HOME/models/local-speech`; OpenAI-compatible cloud speech optional. — [Voice docs](https://paseo.sh/docs/voice); [Changelog](https://paseo.sh/changelog)
- Voice mode design: a hidden agent session on the user's own provider (claude, codex or opencode; example uses Claude haiku) acts as the voice LLM, with an MCP bridge for voice tools and agent control: "Voice mode can launch and control agents." — [Voice docs](https://paseo.sh/docs/voice)
- Permission approvals: a tool-call permission request is sent to connected clients and waits for user approval; all subscribed clients see it, so it can be answered from the phone. — [Happy vs Paseo gist, Apr 2026](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- Permission modes are evolving: Claude "Bypass" approves execution requests from ask rules and hooks while keeping questions and plan review interactive (0.16.0); Claude Auto mode fixed on Bedrock/Vertex (0.17.4); a bug in 0.16.1 concerned Bypass approving without a permission card. — [Changelog](https://paseo.sh/changelog)
- Other pieces: built-in browser with opt-in agent browser tools; plugins that add screens, sidebar items, panels, slash commands, themes, providers and agent instructions, with a plugin gallery since 0.16.0, working on mobile without restart; per-turn and session stats, quota forecasts. — [GitHub repo](https://github.com/getpaseo/paseo); [paseo.sh](https://paseo.sh); [Changelog](https://paseo.sh/changelog)
- Caveats stated by the project: tool filtering "is not a security boundary for an agent that can access the host through a shell"; plugin server code "runs unsandboxed with the daemon user's access on the daemon host." — [MCP reference](https://paseo.sh/docs/mcp); [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)

### Inferences
- The same verbs exist in four surfaces (UI, CLI, SDK, MCP). The MCP surface is what turns "a human controls many agents" into "an agent controls many agents"; the human-facing skills are thin prompt recipes over those tools.
- Because `respond_to_permission` is an MCP tool, a supervising agent can approve a worker's requests, which is powerful and also the reason injection is off by default.
- Hub is the "always-on, event-driven" answer without moving execution to a vendor cloud: Hub only decides when; the user's daemon still runs the agent.

### Gaps
- Mobile push notifications (delivery mechanism, whether via a vendor push service, what triggers them): the changelog mentions finish/completion notifications but no page read documents phone push. Treat phone push as likely but unconfirmed.
- The approval card UX on mobile (what is shown, one-tap allow/always-allow) was not documented in pages read.
- Whether a schedule runs after the daemon was offline at its due time is not stated.
- Hands-free voice details and latency are not documented (README mentions hands-free use). — [GitHub repo](https://github.com/getpaseo/paseo)
- Hub paid tiers/limits and whether Hub is labelled beta: not stated.

## 7. What users praise and complain about

### Takeaway
Praise centres on the phone being a real client, cross-platform reach, switching between providers, and the relay "just working". Complaints centre on regression-prone rapid releases, provider-specific rough edges (Codex tool injection, permission flags, thinking rendering), mobile background behaviour, and single-maintainer risk. Evidence here is weaker than elsewhere: the positive quotes are vendor-curated and the primary Hacker News thread was not read directly.

### Cited Findings
- Vendor-curated X testimonials: "underrated orchestrator", praise for open source, cross-OS and the mobile experience (@ceeebeeebeee); switches between Codex, Claude Code, OpenCode and Pi and connects to VMs through the secure relay (@jasontorres); "the last piece needed to work fully from a phone" (@bevstratov); good interface for Pi (@arnoldgamboa). — [paseo.sh](https://paseo.sh)
- Unprompted mention in an unrelated Hacker News thread (Oct 2026): a user says the Paseo harness "is doing something right", that they switched to it from the TUI, and that cross-agent lead/worker behaviour differs from Claude spawning a Claude sub-agent. — [HN item 50174170](https://news.ycombinator.com/item?id=50174170)
- Second-hand report of the June 2026 Show HN ("Beautiful open-source coding agent interface", ~91–92 points; earlier March 2026 posts ~5 points): a daily user said it "unglued me from my computer"; a critic called shipping code from a phone "not a flex"; another said it matches what Devin desktop and Cursor now do; others asked how a free local-first tool sustains itself. — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [rywalker research note](https://rywalker.com/research/paseo); [HN Showcase listing of the March post](https://www.hnshowcase.com/post/47397226/paseo-run-coding-agents-from-your-phone-desktop-or-terminal-)
- Reviewer's risk list (Nov 2026; the reviewer states he did not install or run Paseo): single maintainer; fast releases with large backlog so "expect regressions"; pre-1.0 CLI renames break scripts; unsandboxed plugins; no performance data. He rates the security docs "clearer than most in this category". — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- Most-reacted open GitHub issues (top by reactions, counts are low, max 10): #416 device auth / TCP relay / client-configurable daemon (Apr 2026); #2803 Pi provider thinking-block split; #3464 "Mobile: queued commands don't execute until app is reopened/foregrounded" (iOS, Aug 2026); #2795 light-theme terminal reports dark background so Codex input is unreadable; #6199 Anthropic progress text shown as collapsed "Thinking"; #3009 Codex agents not exposing injected Paseo/browser MCP tools (36 comments); #3363 "dangerously-skip-permissions is always set" for Claude (Aug 2026); #4448 Gitea/Forgejo PR status calls flooding rate limits across worktrees; #7673 Nix desktop build crash. — [GitHub issues API](https://api.github.com/search/issues?q=repo:getpaseo/paseo+is:issue+is:open&sort=reactions&order=desc&per_page=30)
- Regressions fixed in 0.15.0 illustrate the instability: duplicated Claude subagent rows, agents shown as finished right after creation, sidebar titles that stopped updating. — [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/)
- April 2026 comparison's weaknesses (some now outdated): heavier deployment because a daemon must run; very large source files; remote access needs relay set-up; 200-event timeline cap; copyleft licence (since changed). — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5)
- Positioning against peers in 2026 comparisons: Happy is "a remote, not an orchestrator" (wrapper command + PTY) while Paseo manages agent lifecycle; T3 Code is "closest in shape"; Orca is IDE-first with a mobile companion; the reviewer's verdict is Paseo for headless hosts and scripted orchestration, Orca for IDE-first work. Paseo publishes its own "Open Source Conductor Alternative With Linux, Windows, and Mobile" page. — [Happy vs Paseo gist](https://gist.github.com/felix021/f2a4170d50ce7f797093cd923f2b6ca5); [andrew.ooo review](https://andrew.ooo/posts/paseo-review-orchestrate-coding-agents-desktop-mobile/); [Paseo vs Conductor page](https://paseo.sh/alternatives/conductor)

### Inferences
- The low reaction counts on even the top issues against ~1,000 open issues suggest a long tail of individual bug reports rather than a few widely shared pain points; breadth of providers and platforms is the likely cause.
- The recurring complaint class is "native-feeling parity with the vendor CLI" (thinking display, permission modes, tool injection): the cost of abstracting many agents behind one UI.
- The iOS background-queue issue points at a structural limit of a phone client without server-side queuing on a relay that stores nothing.

### Gaps
- No Reddit threads were retrieved (the project has r/PaseoAI, linked from the site, but its content was not read). — [paseo.sh](https://paseo.sh)
- The June 2026 Show HN thread itself was not located and read; its content above is second-hand.
- No independent hands-on long-term review was found; the most detailed third-party review explicitly did not run the product.
- Whether issue #3363 (always passing skip-permissions to Claude) is still open in substance in Nov 2026 was not verified beyond its presence in the open list.

## 8. Roadmap around orchestration, always-on agents, protocol support

### Takeaway
No published roadmap was found; direction has to be read from the last six weeks of releases, which push steadily toward agents supervising agents, unattended and event-driven runs (heartbeats, schedules, Hub, recovery after restart), multi-machine delegation, and a plugin ecosystem.

### Cited Findings
- The README contains no roadmap section. — [GitHub repo](https://github.com/getpaseo/paseo)
- Orchestration trajectory, Oct–Nov 2026: connected hosts for delegating work to other machines (0.13.0, 24 Oct); plugin tools per agent (0.14.0, 29 Oct); background tasks/agents (0.16.0, 16 Nov); heartbeats, PR/MR watching, plugin agent instructions (0.17.1, 21 Nov); agents can steer turns (0.17.2, 22 Nov). — [Changelog](https://paseo.sh/changelog)
- Always-on trajectory: terminals survive daemon restarts and opt-in agent recovery (0.15.0, 3 Nov); proxy support (0.15.0); Hub sessions can list projects on connected daemons (0.17.1); Hub trigger sources GitHub, Linear, Slack, Discord, schedules, webhooks. — [Changelog](https://paseo.sh/changelog); [Hub docs](https://paseo.sh/docs/hub)
- Protocol: ACP is the generic extension path (pinned ACP agents updated in 0.13.0; ACP thinking-level fix in 0.16.0); new native providers keep arriving (fx in 0.16.0; Antigravity approvals/history in 0.17.1). — [Changelog](https://paseo.sh/changelog)
- Plugin platform: gallery, sidebar views, composer controls (0.16.0); file panels and translations (0.13.0); docs now include publishing, hooks and a migration guide. — [Changelog](https://paseo.sh/changelog); [Getting started sidebar](https://paseo.sh/docs)
- Mobile investment continues: reworked phone layout (0.12.0), foldable layouts (0.13.0), mobile terminal rendering (0.15.0), mobile chat rebuild (0.16.0). — [Changelog](https://paseo.sh/changelog)
- Community-requested, not confirmed as planned: per-device auth with one-time pairing secrets and a TCP relay (#416). — [GitHub issues API](https://api.github.com/search/issues?q=repo:getpaseo/paseo+is:issue+is:open&sort=reactions&order=desc&per_page=30)

### Inferences
- Monetisation and roadmap converge on Hub: the daemon stays free and local, while team-shared triggers and history are the hosted offering.
- Expect continued churn in CLI flags and config until 1.0; nothing found indicates a 1.0 date.

### Gaps
- No official roadmap, milestone list or maintainer statement of future plans was found; everything above is extrapolation from shipped releases.
- No statement found on Agent2Agent or other inter-agent protocols beyond ACP and MCP.

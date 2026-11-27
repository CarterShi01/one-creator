# OC today: the 「自动化」 area (中控 seat, 执行/hosting, 消息, 定时) as implemented on master

> ⚠️ 历史调研档：这是 2026-11-24 对当时 master 的代码阅读快照，路径和能力可能已经变化；现状以 `docs/design/` 和当前源码为准。

Scope: local repository (this repository) at master `c02231a93` (2026-11-24). All sources are repository files, cited as `path:line`. Line numbers marked `~` are approximate (read through a filtered view). Nothing here was run: this is a reading of code and documents, not a test. "Code" outranks "document" wherever the two disagree, and each disagreement is called out.

Vocabulary used by the product (a user must learn these): 中控 = router seat; 说明书 = definition; 值守 = on duty; 托管 = hosting; 自动驾驶 = the unattended Task mode; 租约 = lease; 领取 = claim.

---

## 1. 中控 connection: every step from "I have a resident agent" to "it is on duty"

### Takeaway
The in-app part is two clicks and one copied sentence (`请用 OC 的 automation/router 开始替我值守。`), but it sits on top of a separate Agent-connection flow (MCP URL + OAuth consent + a registration sentence), and "on duty" is only sustained if the resident agent schedules its own `check-in` at least every 30 minutes. OC has no way to make it come back in a default install, because the wake channel is an operator-configured plugin that is off by default. No resident agent is named anywhere in code; Hermes, Muse and Grok Bot appear only in documents, and none has been verified as a 中控.

### Cited Findings

**A. Prerequisite: the resident agent must already be a connected Agent (Agent › 接入新 Agent)**
- The 中控 page lists only already-connected connections; with none it shows `还没有接入任何 Agent。去接入一个 →` linking to `/cockpit?v=agent` — `frontend/workspace/src/surfaces/automation/router-surface.tsx:17,42`.
- Candidates are the union of the person's OAuth connections and the agents in Work's dispatch status, keyed by OAuth `client_id` — `oc_app/modules/automation/router/application/service.py:193-221`.
- Connecting is "one MCP address and one browser consent": page copy `接入只有两样东西：一个 MCP 地址，和你在浏览器里同意一次。不需要在 Agent 那台机器上安装 OC，OC 也不发现、不安装、不启动 Agent。` — `frontend/workspace/src/surfaces/agent/agent-page.tsx:~76`.
- What the user copies for known CLIs: `claude mcp add --transport http oc <origin>/mcp` then `/mcp` inside Claude Code and a browser consent; `codex mcp add oc --url <origin>/mcp` then `codex mcp login oc` — `distribution/bundle/setup.py:64-82`.
- What the user copies for any other agent (the path a resident chat agent would take) is one Chinese sentence asking the agent to add `<origin>/mcp` as a streamable-http MCP server named `oc`, start its MCP login, and call `work/claim/register-agent` once — `distribution/bundle/setup.py:~84-90`.
- A second copy-paste follows consent: `再把这句话发给 Agent，让它完成登记` / button `复制登记指引`; until then the card reads `尚未登记 · 种类未知` — `frontend/workspace/src/surfaces/agent/agent-page.tsx:~49,~91-96`; the sentence is `请调用 OC 的 work/claim/register-agent 登记你自己…` — `distribution/bundle/setup.py:~96-101`.
- Agent kinds the connect contract names: `claude`, `codex`, `pi`, `copilot`, and `mcp` ("Generic MCP") — `distribution/bundle/setup.py:27-29`. `hands/adapters/agents.json` lists four: Pi, Codex, Claude Code, GitHub Copilot. No resident/chat agent (Hermes, Muse, Grok Bot, WorkBuddy, OpenClaw) is in either list.

**B. In-app steps on 自动化 › 中控**
- The empty state is titled `三步设好中控` with intro `中控是你自己的一个常驻 Agent。OC 把进来的每件事交给它，它挑要紧的告诉你，并把活派给干活的 Agent。没有中控也不影响使用：所有事会直接通知你。` — `router-surface.tsx:149-151`.
- Step 1 `选一个常驻 Agent，设为中控`: each candidate row shows label, kind and `最近来过：…`/`还没有来过`, with a `设为中控` button — `router-surface.tsx:43-47,153-155`. It posts `{client_id,label,agent}` to `POST /v1/automation/seat` — `router-surface.tsx:128-131`; only a signed-in person may do this (`only a signed-in person can change the router or its definition`) — `service.py:272-289`.
- The consequence shown under step 1: `设为中控后，这个连接只能读消息、派活、转达你的回答和查看进度；它改不了你的项目和资料。` — `router-surface.tsx:155`.
- Step 2 `对它说这句话`: a code block plus a `复制` button — `router-surface.tsx:50-54,156`. The sentence is a server constant: `请用 OC 的 automation/router 开始替我值守。` — `service.py:~188`. The user pastes it into the resident agent's own chat, outside OC.
- Step 3 `之后只和它聊` (no action): `想知道全貌时回到 OC：你的东西都在，每件事怎么处理的都有记录。` — `router-surface.tsx:157`.
- Optional: the 说明书 editor below, with fields 方向 / 怎么跟我说话 / 其他约定, 自主程度 (`只转达` / `先问我` / `自动处理`), and 分类 (per-type handling `只记录` / `告诉我` / `先问我` / `自动建任务`), saved as immutable versions with `历史版本` / `恢复这一版` — `router-surface.tsx:88-116`, `hub-labels.ts:10-17`. Defaults exist, so editing is not required: seven built-in types and a default "how to talk to me" text — `oc_app/modules/automation/router/domain/model.py:38-66,148-159`.

**C. What the agent must do**
- It gets nine tools under `automation/router`: `check-in`, `inbox`, `decide`, `open-work`, `status`, `relay-answer`, `control`, `recall`, `definition` — `oc_app/capabilities/automation/router.py:14-151`.
- Role instructions (English, read by the agent): `Start with check-in, then definition … Then loop: inbox, decide every item it returns, check-in again later. If you can schedule yourself, call check-in every few minutes; OC never calls you with content.` — `router.py:128-131`.
- `check-in` stamps `last_check_in_at` and returns counts, paused flag, definition version and a `next` hint — `service.py:376-393`. `inbox` returns up to 50 items waiting for the router, each with `suggested_type`, `handling`, `from_outside`, and a 400-character instruction — `service.py:395-420`.
- Every router tool refuses any connection that does not hold the seat: `this connection is not the router; a person sets it in OC under 自动化 › 中控` — `service.py:70-80`.
- Host-enforced limits: inferred (not explicitly requested) task creation only when autonomy is `auto` and the message type is handled `auto`; tasks originating from outside content are created as manual and wait for the person's confirmation; 50 new tasks per day; `acceptance` is mandatory — `service.py:452-486`, `model.py:34`.
- The seat narrows the connection: after token verification a seated connection gets `contexture_select = ("automation/inbox","automation/router","automation/review")` — `oc_app/bootstrap/authentication.py:49,53-77`; a credential carrying that ceiling is refused on ordinary HTTP routes — `oc_app/platform/http/authentication.py:115`. So the seated connection can no longer open `project`, `work` (including `work/claim/register-agent`) or files.

**D. How liveness is shown**
- Five health states computed server-side: `none` / `paused` / `waiting` (never heard from) / `on` / `absent`; `on` means a check-in within 30 minutes (`SEAT_LIVENESS_SECONDS = 30 * 60`) — `model.py:28-30,219-230`.
- Labels: `还没有中控` / `值守已暂停` / `等它第一次来` / `正在值守` / `中控没有来` — `hub-labels.ts:18-20`.
- Status line: `<label> 正在值守 · N 分钟前来过`; before first check-in: `已把 <label> 设为中控，它还没来过。对它说下面这句话，它就开始值守。`; when absent: `<label> 已经 … 没来了。这期间的事都直接通知你。`; the copy-sentence block reappears whenever health is not `on`/`paused` — `router-surface.tsx:140-144,162`.
- Three counters link out: 等你 / 等中控 / 执行中 — `router-surface.tsx:163-167`. Controls: `暂停值守`/`恢复值守`, `换一个中控`, `取消中控` (two-step confirm) — `router-surface.tsx:168-174`.

**E. What happens when it goes silent**
- "Who an item waits for" is computed, not stored: a non-urgent new message waits for the router only while the seat is `on` and the message is under 10 minutes old (`ROUTER_GRACE_SECONDS`); otherwise it waits for the person. Urgent messages never wait for the router — `model.py:31-32,274-306`.
- The message detail says so: `中控还没处理。超过十分钟没处理，它会直接来找你。` — `frontend/workspace/src/surfaces/automation/messages-surface.tsx:62`.
- Invariant: `Without a router, or when it stops checking in, every item waits for the person.` — `oc_app/capabilities/automation/domain.yaml:23`.
- Browser push and system notifications are not delayed while a router is on duty: `中控值守时，系统通知和浏览器推送照常立即发出，不按"先等中控"延后。` — `docs/design/20-modules/automation.md:116`.

**F. Waking the router (the only OC → agent signal)**
- New messages fan out to browser push, then to an "Agent notification publisher" — `oc_app/modules/automation/delivery/application/fanout.py:1-22`. `RouterWakeGate` coalesces: while a seat is `on`, it rings once and not again until the router checks in — `oc_app/modules/automation/router/application/wake.py:26-43`.
- The wake carries no content, only an instruction to open `automation/router` and call `inbox` — `oc_app/modules/automation/delivery/api/agent_notifications.py:39-44`.
- The publisher is empty unless an operator sets both `OC_AGENT_NOTIFICATION_PLUGIN` and `OC_AGENT_NOTIFICATION_ROUTES` (an absolute route file); the plugin must be an external module — `oc_app/modules/automation/delivery/adapters/agent_plugins.py:16-37`.
- The only in-repo plugin supports three providers: `workbuddy`, `grok-bot`, `du-mate` — `integrations/agent_adapters/routes.py:16`; adapters `WorkBuddyLocalAssistantAdapter`, `GrokStandardWebhookAdapter`, `DuMateSessionEventAdapter`; `QwenWorkHookAdapter` has only a `render`, no `deliver` — `integrations/agent_adapters/providers.py:62,85,120,149-158`.
- An internal inventory states the native runtime does not configure the plugin, so "OC will not proactively call any Agent" — `docs/briefs/oc-data-action-inventory/04-automation-message.md:30`, `docs/briefs/oc-data-action-inventory/05-agent-hosting.md:242`.
- Routes only fire for priority `high` or above by default (`minimum_priority: str = "high"`) — `agent_notifications.py:~105`.

**G. Which resident agents are named**
- Code: none. A grep for `hermes` across `oc_app`, `hands`, `frontend/workspace/src`, `frontend/client/src`, `autopilot/oc_autopilot` finds only architecture-registry entries about ADR 0149 ("Hermes family … exit OC core") — `oc_app/architecture/sources.py:35`. The router role text says only "the Agent the person named their router" — `router.py:1`.
- Documents: the design brief names `Muse、Grok Bot、Hermes 这类` as the intended resident agents — `docs/briefs/automation-hub-design.md:12-13`. The handoff says to test with Hermes as a stand-in: `用 Hermes 当中控（它只是先顶替常驻 Agent 走通流程）` — `docs/briefs/automation-hub-handoff.md:103`. One backend test uses a principal called `muse` — `oc_app/tests/check_automation_mcp.py:161`.
- Whether Muse and Grok Bot can attach a custom MCP server or be woken by an outside event is unknown: `调研时没有查到确认。如果只能定时拉取，中控的反应是分钟级` — `automation-hub-handoff.md:115`; same in the design brief — `automation-hub-design.md:526-527`.

### Inferences
- End-to-end user actions (counting each copy, paste, click and consent) for a generic resident agent: open Agent › 接入新 Agent (1); copy the connect sentence (2); paste it into the agent (3, outside OC); approve in the browser (4); copy the registration sentence (5); paste it (6, outside OC); open 自动化 › 中控 (7); click `设为中控` (8); copy the duty sentence (9); paste it (10, outside OC). Ten actions, three of them leaving the app, three separate sentences, before the page can say `正在值守`. Editing the 说明书 is extra.
- Order matters and the UI does not say so: registration (`work/claim/register-agent`) is outside the router ceiling, so it must happen before `设为中控`; afterwards the seated connection cannot call it.
- A seated agent loses everything except the router surface on that connection. A resident agent that the person also wants to use for project work needs a second connection (a second OAuth client), which the UI does not explain.
- Staying "on duty" is entirely the agent's responsibility in a default install: there is no wake route, and the role text only says "If you can schedule yourself". The user-facing sentence does not mention scheduling at all, so an agent without a scheduler will check in once, show `正在值守` for 30 minutes, then flip to `中控没有来` with no explanation of the cause or remedy.
- The 10-minute grace window means a router that polls less often than every 10 minutes will systematically miss items (they revert to the person first). The role text's "every few minutes" matches this, but nothing enforces or displays the agent's actual cadence beyond "N 分钟前来过".
- Because push notifications are not deferred, a working router means the person is told twice (by OC and by the router) — acknowledged as unbuilt item R1.

### Gaps
- Whether any real resident agent (Hermes, Muse, Grok Bot) completes this flow: unrun. Handoff item T2 (three loops with Hermes) and T10 (real resident agent) are open — `automation-hub-handoff.md:103-107,115`.
- Whether a chat-style resident agent can perform MCP OAuth from the generic sentence: not established by anything in the repository.
- The exact line of `minimum_priority` and the setup-sentence lines are approximate; the content is verbatim.

---

## 2. Hosting (自动化 › 执行): this computer, headless servers, and the machinery underneath

### Takeaway
On a desktop build that carries the hosting component, hosting is one button (`在这台电脑上开启托管`) plus one folder pick per project; the client registers the machine, spawns a bundled Python component, and supervises it. Underneath is the former "OC Autopilot": a lease-polling driver that opens sessions in a locally started, patched Omnigent 0.14.0 through Omnigent's private HTTP session API with "native" harnesses — not ACP. The component is only built for Linux x86_64/arm64, so on Windows and macOS clients the panel reads `不可用`; the headless path is a `curl | sh` command with a one-time code and terminal questions.

### Cited Findings

**A. User steps, "这台电脑" (desktop client only)**
- The panel renders only when the platform bridge exposes `hosting` (the Electron client); a browser has none — `frontend/workspace/src/surfaces/automation/machines.tsx:192,205`, `frontend/workspace/src/platform/hosting.ts:1-8`.
- Precondition: the client is connected and signed in to an OC, else `请先连接一个 OC，并允许这台电脑连接。` — `frontend/client/host/lib/hosting.cjs:300-301`, `hosting.ts:76`.
- Off state copy: `开启后，OC 会在这台电脑上自己领取「自动驾驶」任务，启动这里已经安装并登录的 Agent，一轮轮推进到验收通过。不需要安装别的东西。` `第一次开启时，这台电脑会登记到你的 OC。` Button: `在这台电脑上开启托管` — `machines.tsx:64-67`.
- On click the client main process: requests a one-time code from `POST /v1/account/autopilot/registrations`; passes it to the component over stdin (`{action:"enable", oc_url, token, label}`); the component exchanges it at `/v1/account/autopilot/register` for a machine `hand` credential kept in its private state; the client then spawns `run --owned` and keeps stdin open — `hosting.cjs:298-320`, `frontend/client/host/main.cjs:373-386`, `autopilot/oc_autopilot/hosting.py:102-119`, `oc_app/http_api/account.py:281-312`. The page never sees the code or credential — `hosting.cjs:5-11`.
- Mandatory second step, not stated on the button: until a project folder is mapped nothing is claimed — `还没有项目文件夹，所以现在不会领取任何任务。` The user picks an OC project in a select, clicks `选择它在这台电脑上的文件夹…`, and a native folder dialog opens — `machines.tsx:87-100`, `main.cjs:~1041-1049`. Whole disks and the home directory are refused: `这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。` — `hosting.ts:81`.
- Optional: `检查这台电脑上的 Agent` (this is what starts the engine for detection; 180 s timeout) shows each agent as `就绪` / `需要登录` / `版本过低` / `未知`; missing ones are hidden; if none: `没有找到已安装的 Agent。先在这台电脑上安装并登录 Claude Code、Codex 或其他支持的 Agent。` — `machines.tsx:104-114`, `hosting.cjs:24,398-406`, `hosting.ts:86-89`.
- Optional `更多设置`: `同时进行的任务数` (1–4 in the UI; component allows 1–8) and `开启完全放权…` with a warning `完全放权会让 Agent 不经询问执行任何命令，只建议在专用的虚拟机或容器里使用。` — `machines.tsx:117-133`, `autopilot/oc_autopilot/config.py:26`. Changing a setting restarts the running component — `hosting.cjs:391-392`.
- Then a task must be created in 「自动驾驶」/托管 mode (工作 › create task shows a 托管 readiness block; with no hosting machine it points back: `到「自动化 → 执行」开启托管 →`) — `frontend/workspace/src/surfaces/work/create-task.tsx:11-29`. The router can also create one via `open-work` with `agent`/`machine` set (`unattended=True`) — `service.py:~488-497`.

**B. User steps, headless server ("添加没有桌面的电脑")**
- Entry: `＋ 添加没有桌面的电脑` on the 托管中的电脑 section — `machines.tsx:209`. Three listed steps: (1) install and log in an agent on that server (`当前支持 Linux x86_64 与 arm64，不需要系统 Python`); (2) click `生成安装命令` — a command containing a one-time code (`1 小时内有效，只能用一次`), copy it; (3) paste it in the server's terminal; `装好后它会自动连上这个 OC、启动后台服务，并问你为哪些项目、在哪个文件夹干活。` Then the panel polls until `已上线：…。现在新建任务时选「自动驾驶」即可。` — `machines.tsx:160-187`.
- The command is `curl -fsSL <official>/autopilot/install.sh | sh -s -- --oc … ` with `{token}` substituted; it is served from the official site, and when the OC has no official origin the page says `这个 OC 还没有提供无界面电脑的托管安装包。` — `distribution/bundle/setup.py:127-161`, `machines.tsx:173-177`, `frontend/workspace/src/query/views/dispatch.ts:196-199`.
- Follow-up CLI on the server: `oc-autopilot project add <项目名> <文件夹>`; background service via systemd/launchd; other subcommands `agents`, `set`, `schedule`, `status`, `doctor`, `disconnect` — `autopilot/oc_autopilot/cli.py:52-105,443-502`, `autopilot/README.md` (table and settings section).
- A device-code fallback exists in the CLI (`oc-autopilot connect <OC 地址>` prints a URL and `接入码`, then asks to paste an authorization code) — `cli.py:60-83`, `autopilot/oc_autopilot/pairing.py:66-150`.

**C. The bundled component**
- It is the `autopilot/` package ("OC 自动驾驶 (OC Autopilot)"): a standard-library Python driver (`oc_autopilot/`) plus a slim Omnigent build (`autopilot/omnigent/`) — `autopilot/README.md:1-16`.
- Omnigent pin: repository `omnigent-ai/omnigent`, commit `fc89a3ba…`, version `0.14.0`, license Apache-2.0, `"status": "alpha"`, two patches — `autopilot/omnigent/upstream.json`. Patches are small: 98 + 34 lines touching `onboarding/secrets.py`, `runtime/compaction.py`, `server/server_config.py` (making three imports optional) and a Cython/unicode fix — `autopilot/omnigent/patches/0001-oc-autopilot-slim.patch`, `0002-native-cython-unicode.patch`. Removed dependencies: `claude-agent-sdk`, `openai`/`openai-agents`, `tiktoken`, `pillow`, `keyring` — `autopilot/omnigent/requirements.in:1-5`.
- Packaged into the client under `resources/hosting` with a manifest `hosting.json` (schema `oc.client-hosting/1`); without it the panel reports `not_bundled` — `hosting.cjs:59-99`, `frontend/client/host/electron-builder.config.cjs:10-19`. The release build stages it only when `OC_HOSTING_BUNDLE` is set — `frontend/client/host/scripts/build-runtime.cjs:61-70`.
- Platform matrix of the component: `SUPPORTED_PLATFORMS = ("linux-x86_64", "linux-arm64")` — `deployment/official/autopilot_bundle.py:35`. Unavailable copy: `这个版本的 OC 在这台电脑的系统上还不能托管 Agent。` — `hosting.ts:74`.
- Control plane between client and component: one JSON request on stdin, one JSON document on stdout, actions `status / agents / enable / disable / project-add / project-remove / configure` — `autopilot/oc_autopilot/hosting.py:25-27,166-182`.

**D. How it starts agents — adapter list, detection, install, login**
- The engine interface is four verbs plus readiness (`ensure_ready`, `open`, `send`, `stop`, `state`, `find`) — `autopilot/oc_autopilot/engine/base.py:43-50`. The only implementation is `OmnigentEngine` — `autopilot/oc_autopilot/engine/omnigent.py:110`.
- Engine start: `omnigent server --host 127.0.0.1 --no-open --background`, wait up to 60 s for `/health`, then `omnigent start --server <url> --non-interactive` to register this machine as a Host, wait up to 60 s — `omnigent.py:177-222`.
- Adapter list (agent id → Omnigent harness → label) — `omnigent.py:51-69`:
  - `claude` → `claude-native` → Claude Code
  - `codex` → `codex` (the wrapped harness, deliberately not `codex-native`) → Codex
  - `cursor` → `cursor-native`; `opencode` → `opencode-native`; `qwen` → `qwen-native`; `kimi` → `kimi-native`; `kiro` → `kiro-native`; `goose` → `goose-native`; `antigravity` → `antigravity-native`; `pi` → `pi-native`
  - `copilot` → `copilot` (GitHub's SDK, enabled per machine with `oc-autopilot agents --enable copilot`)
- Same eleven ids are hard-coded in three more places: `autopilot/oc_autopilot/config.py:19-20`, `frontend/client/host/lib/hosting.cjs:30-31`, `distribution/bundle/setup.py:34-38`.
- Why Codex is special: `Omnigent 0.14's native terminal forwarder does not expose session-scoped bundle tools to Codex; it only sees MCPs from the person's global config.` — `omnigent.py:53-57`. Codex is also pinned to a tested model (`TESTED_MODELS = {"codex": "gpt-5.6-sol"}`) and run with `HARNESS_CODEX_MINIMAL_CONFIG=1` so it does not inherit the person's model, MCP servers, plugins or hooks — `omnigent.py:71-95`.
- Detection is delegated: readiness comes from the Host's `configured_harnesses` report at `GET /v1/hosts`, "never a second detection of our own"; values map to `ready` / `unavailable` / the Host's own string (`binary-missing`, `needs-auth`, `version-too-low`) — `omnigent.py:16-17,233-243`, `hosting.py:29`.
- Install and login are the user's job, outside OC: native harnesses "run the vendor CLI the person installed and signed in" — `omnigent.py:42-44`. OC never installs an agent. Copilot's SDK install has no in-app entry — `docs/briefs/local-hosting-in-client-handoff.md:110`.
- Session creation: `POST /v1/sessions` (multipart) with a session-scoped bundle whose `config.yaml` names one harness and exactly one tool, an MCP server `oc` at `<oc>/mcp` with an `Authorization: Bearer <machine credential>` header; `os_env` is `caller_process` with `sandbox: none`; then `POST /v1/sessions/{id}/events` with the first message — `omnigent.py:252-297,319-334`. Follow-ups are `message` events; stopping is a `stop_session` event; state is `GET /v1/sessions/{id}`, with pending elicitations mapped to `waiting_input` — `omnigent.py:336-371`.
- Permission modes: Claude gets `permission_mode: auto` by default and `bypassPermissions` under full access; Codex/Cursor/Kimi get `yolo: <full_access>`; others follow the agent's own settings — `omnigent.py:261-268`.
- ACP: the hosting code contains no ACP. A repository-wide grep for "ACP"/"Agent Client Protocol" outside `docs/` and `vendor/` returns nothing in `autopilot/`, `oc_app/`, `frontend/`. The positioning study states `ACP 当前未实际启用` and that Omnigent "对外是自己的私有 Session API，ACP 客户端不能直接连它" — `docs/research/agent-connection-protocol-positioning-2026-11-09.md:28-29,100`. That study predates the Autopilot rewrite (it describes `claude-sdk`/`copilot`/`pi` harnesses under `hands/providers/omnigent/`, lines 102-106), while today's code uses the `*-native` terminal-forwarder harnesses; in both, OC speaks Omnigent's session API, not ACP.

**E. How tasks reach it (lease protocol)**
- The driver talks to OC only through MCP (`contexture_discover` → `contexture_open` → `contexture_invoke`), resolving tool paths per session — `autopilot/oc_autopilot/oc.py:1-7,130-203`.
- Tools used: `work/claim/register-agent` (with `wake="resident"`, machine, capacity, version, projects, schedules), `next-task` (agent, machine, slot), `check-lease`, `report-progress`, `release-task`, plus `work/create-task` for local schedules — `oc.py:215-248`. Full role: `register-agent`, `next-task`, `claim-task`, `report-progress`, `check-lease`, `ask-human`, `submit-task`, `release-task` — `oc_app/capabilities/work/claim.py:116-135`.
- Loop: tick every 5 s; ask for work every 10 s on free slots; re-register every 600 s; default concurrency 1 — `autopilot/oc_autopilot/driver.py:39-41,160-180`, `config.py:132-142`.
- Server side: only `wake="resident"` callers may name a machine; unattended tasks are offered only to them — `oc_app/modules/work/application/leases.py:555-593,609-658`. Lease TTL 900 s, report interval `ttl/3` = 300 s, unclaimed reminder 1800 s, 3 expiries, one task per agent — `oc_app/modules/work/policies/task_lease.py:~66-76`.
- The agent session itself holds the lease token and calls OC: the first message embeds the task, the token, and the unattended rules (use `ask-human` instead of waiting at a terminal; `report-progress` returns the person's instruction; publish evidence then `submit-task`) — `autopilot/oc_autopilot/prompts.py:12-48`. The driver never submits for the agent — `driver.py:13-15`.
- Supervision: an idle session without a submission gets a "continue" nudge up to `max_rounds` 8; a stalled (20 min) or failed session is restarted up to `max_restarts` 2; a task over 180 minutes is handed back as blocked; daily cap 8 tasks; 5 GB free disk required — `driver.py:449-518`, `config.py:132-142`, `autopilot/README.md` (budget section). Limits live on the machine: `中心 OC 不能远程调高`.
- With concurrency above 1 (or `worktrees always`) each attempt gets a git worktree on branch `oc/<project>-<task>-a<attempt>` under the component's state dir — `driver.py:262-368`.
- Process ownership: closing stdin makes the component release every held lease and exit; the client restarts a self-exited component after 2/5/15/60 s and gives up after more than four exits in ten minutes — `cli.py:~300-337`, `driver.py:193-204`, `hosting.cjs:27-28,240-259`. Closing the window keeps hosting in the tray; quitting asks `退出 OC 会停止这台电脑的托管` — `main.cjs:652-661`. On app start hosting resumes by itself — `hosting.cjs:409-417`, `main.cjs:1119`.

**F. What the user sees while it runs**
- This computer: badge `托管中` / `正在开启` / `正在停止` / `需要处理` / `未开启` / `不可用`; status `正在做 N 个任务。` or `托管已开启，正在等待「自动驾驶」任务。` plus `今天已开始 x/y 个。` and `关掉窗口后 OC 会留在后台继续托管。`; one line per held task: `标题 · agent · 第 N 轮 · 重来 N 次` — `machines.tsx:54-55,74-78`.
- All machines (`托管中的电脑`): `在线 · 托管中` / `离线 · 最后在线 …`, version, ready agents, load, served projects, held tasks with last progress sentence, `移除` — `machines.tsx:138-158`.
- The rest of 执行: header `N 个任务等你回答 · N 个正在做 · N 个等 Agent 来领`; sections `等你回答`, `正在执行` (per lease: state chip, `Agent · 自动驾驶 · <machine>`, `第几次领取`, `租约到期`, last progress sentence and percent), `等待领取` per project with pause/resume; global `暂停全部派发`; footer shows 租约 / 汇报间隔 / 无人领取提醒 durations — `frontend/workspace/src/surfaces/automation/running-surface.tsx:18-38,83-113`.
- There is no transcript, terminal, diff, tool-call stream or live log. The page comment is explicit: "It shows Tasks and their leases, never an Agent's sessions: those are the Agent's own business." — `running-surface.tsx:~57-59`. Progress is the one sentence the agent or driver writes via `report-progress`.
- The toolbar still says `Agent 自己来领就绪的任务，OC 不启动任何 Agent。` on the same page whose first hosting paragraph says OC `启动这里已经安装并登录的 Agent` — `running-surface.tsx:85` vs `machines.tsx:64`.

**G. How failures surface**
- Ten closed error codes with Chinese sentences (`not_bundled`, `not_connected`, `registration_refused`, `registration_failed`, `component_failed`, `start_failed`, `keeps_stopping`, `invalid_project`, `invalid_request`, `busy`) — `hosting.ts:73-84`. Component stderr is discarded so local paths never reach the page — `hosting.cjs:168-169`; the diagnostic log records only `stage / result / code` — `hosting.cjs:118-120`.
- "Running" is inferred: `The component has no "ready" message; a process that is still there after its start-up checks is running` — phase flips to `on` after 1.5 s — `hosting.cjs:237-239`.
- Engine missing or failing: the driver logs and retries every 60 s while the page still shows `托管中`; only `检查这台电脑上的 Agent` reveals `托管引擎没能启动，暂时读不到 Agent 的状态。` — `driver.py:145-157`, `machines.tsx:106`, `local-hosting-in-client-handoff.md:107-108`.
- Per-task failures are written to the task, not the hosting panel: release reasons such as `这台机器没有为该项目配置文件夹`, `项目磁盘可用空间不足 … GB`, `无法开会话：…`, `已经发动 N 轮仍未提交，交给人处理`, `会话在等权限确认，无人值守下没人能答` — `driver.py:376,387,414,508,516`. Blocked releases become messages of type `work.lease.blocked`, which the default definition files under 执行受阻 / `告诉我` — `model.py:49-51`.
- A permission prompt inside an unattended session cannot be answered from OC: after the stall window the session is killed and restarted, then given up — `driver.py:515-518,520-524`.

**H. Where the Omnigent-derived code is, and how much is still used**
- Live: `autopilot/oc_autopilot/engine/omnigent.py` (407 lines, OC's HTTP client for Omnigent) and `autopilot/omnigent/` (pin, two small patches, dependency lock). Omnigent's source is not vendored; it is fetched at build time from the pinned commit — `autopilot/omnigent/upstream.json`, `autopilot/README.md:8-14`.
- Used surface of Omnigent: the CLI commands `server` and `start`; HTTP `/health`, `/v1/hosts`, `POST /v1/sessions`, `POST /v1/sessions/{id}/events`, `GET /v1/sessions/{id}`, `GET /v1/sessions/{id}/items`, `GET /v1/sessions`. The web UI is skipped at build (`OMNIGENT_SKIP_WEB_UI=true`) — `upstream.json`, `omnigent.py:6-17`.
- Retired: the earlier server-side Omnigent provider (`hands/providers/omnigent/…`, 15 patches) described in the positioning study no longer matches the tree; project memory records "Omnigent+Prefect deleted" from OC core, with a "slim patched Omnigent" surviving only inside Autopilot. ADR 0166 confirms: `托管组件就是原来的驱动器与引擎，租约协议与本机名单的权威不变` — `docs/adr/0166-hosting-agents-is-part-of-the-oc-application.md:5`.
- Residual naming: user-facing code still says "OC 自动驾驶" in the setup contract label, the CLI, driver progress reports (`OC 自动驾驶在 … 上开工`) and prompts, although ADR 0166 §1 says the product name should no longer appear — `distribution/bundle/setup.py:146`, `driver.py:427`, `prompts.py:13`, ADR 0166 line 24.

### Inferences
- Minimum user actions for hosting on a capable desktop: open 自动化 › 执行 (1), click enable (2), choose a project (3), click the folder button (4), pick a folder in the system dialog (5), then create a 托管 task elsewhere (6+). Agents must already be installed and logged in outside OC. No secret is copied. This is the lowest-friction path in the whole area — but it exists only on Linux desktop builds staged with `OC_HOSTING_BUNDLE`.
- The primary client platforms (Windows, then Mac, per project memory and the handoffs) get `不可用` and are pointed at the headless command, which itself supports only Linux. So for a Windows or Mac user today, unattended work requires a separate Linux machine, a terminal, a pasted `curl | sh` command with an embedded one-time secret, and CLI questions.
- The architecture has three stacked supervisors (Electron main → Python driver → Omnigent server + Host → vendor CLI through a terminal forwarder). Two of the three boundaries have no readiness signal (client→component is a 1.5 s timer; driver→engine is a 60 s retry), which is why "托管中" can be shown while nothing can run.
- OC deliberately shows leases rather than sessions, so compared with agent-control tools the user cannot watch an agent work, answer its permission prompt, or see a diff from OC; the only interaction channels are `ask-human` questions, the one-line progress, and pause/redirect/stop through lease `control`.
- The eleven-agent list is inherited from Omnigent's harness names and duplicated in four files; only Claude Code and Codex are named in the Windows fallback plan and in the handoff's real-machine test, so the other nine are best read as "whatever the pinned Omnigent claims", unverified by OC.
- Possible defect (document and code disagree, not run): the driver still sends `detail` to `register-agent` (`autopilot/oc_autopilot/oc.py:230`), but the tool no longer accepts it (`oc_app/capabilities/work/claim.py:17-26`); ADR 0164 says callers passing deleted parameters "会收到参数错误" and asserts that the installed Autopilot "只传 agent / wake=resident / machine / …" (ADR 0164 lines 41-42). The driver file's last commit predates the ADR 0164 commit. If the MCP layer rejects unknown arguments, machine registration fails (logged as a warning, `driver.py:139-141`) and the machine would not appear under 托管中的电脑. Needs a real run.

### Gaps
- Nothing in hosting has run end to end on a real desktop: the dev box had "无 root、无 Electron、无 Omnigent 引擎" — `local-hosting-in-client-handoff.md:28`.
- Whether any shipped installer actually contains `resources/hosting` is not recorded in the repository; `frontend/client/host/build/hosting` does not exist in this checkout.
- Whether the Contexture MCP layer rejects the stale `detail` argument was not determined.
- Omnigent's source is not in the tree, so what each `*-native` harness does internally (PTY forwarding, SDK, or ACP) could not be read; the positioning study also lists this as unverified for `pi`.

---

## 3. 自动化 › 消息 and › 定时 (brief)

### Takeaway
消息 is a two-pane inbox where every item is labelled with who it is waiting for and carries its handling history; 定时 is a read-only record of schedules that agents run on their own side.

### Cited Findings
- Tabs: 中控 / 消息 (with a count badge) / 执行 / 定时 — `frontend/workspace/src/surfaces/automation/hub-surface.tsx:15-20`.
- 消息 filters: 在等谁 (`等你` default / `等中控` / `执行中` / `已结束` / `全部`) and 类型 (from the definition's types); header `N 条等你 · N 条等中控 · N 条执行中` — `messages-surface.tsx:16-19,105-113`.
- Detail pane: type and waiting state, summary, `该做什么`, `处理经过` (each decision as `中控（label）：建了任务，等你确认。…` with the person's quoted words), a jump link to where the matter is handled, and actions `标记已读`, `确认完成`, `两小时后提醒` — `messages-surface.tsx:45-70`, `hub-labels.ts:22-37`.
- Tasks born from outside content stop for confirmation: `这个任务源自外部内容，所以先停在这里。你确认后才会交给 Agent。` with `确认，交给 Agent` / `不做` — `messages-surface.tsx:51-56`.
- Empty state: `现在没有需要你处理的事` / `Agent 需要你决定或回答时，会出现在这里。` — `messages-surface.tsx:100-102`. A browser-push setup prompt appears on the `等你` filter — `messages-surface.tsx:116`.
- 定时 header: `N 个定时任务 · 来自 N 个 Agent` and `这些定时任务跑在各个 Agent 自己那边。OC 只记录，不执行也不触发。` — `schedules-surface.tsx:125`. Overview shows agents online, a 24-hour "下一班次" rail, upcoming and failing jobs; a job page shows next run, last result, the task text, run history and outputs — `schedules-surface.tsx:67-83,91-105,129-135`.
- No edit controls: `要修改、暂停或立即运行这项自动化，请在它所在的 Agent 里操作；OC 只显示它上报的定义与运行。` — `schedules-surface.tsx:131`. Data comes from agents calling `automation/reports` — `oc_app/capabilities/automation/role.py:~24-27`.
- Separately, a hosting machine can hold local schedules (`oc-autopilot schedule …`) that create an unattended task in OC when due — `cli.py:468`, `driver.py:172-173`; this has no UI in the desktop panel.

### Inferences
- 定时 only has content if a connected agent both has its own scheduler and bothers to report to `automation/reports`; for a user with only Claude Code/Codex it will normally be empty.
- The single schedule mechanism that does produce OC work (Autopilot local schedules) is CLI-only and therefore unreachable from the one-button desktop path.

### Gaps
- The reporting flow for 定时 from a real agent was not traced beyond the role description.

---

## 4. Known gaps recorded in the documents (unverified T items, unbuilt R items)

### Takeaway
Both features are merged but essentially untested with real agents: every real-agent, real-Electron and real-OS check is still an open handoff item, and the largest unknowns (Windows hosting, whether real resident agents can connect or be woken) are explicitly unresolved.

### Cited Findings

**中控 — unverified (`docs/briefs/automation-hub-handoff.md`)**
- Status line: `真实部署、真实 Agent 和 Electron 客户端没有跑` — line 6.
- T2 three router loops with Hermes (dispatch, question relay, report-back) — lines 103-107.
- T3 ceiling: router credential must be refused on `project`/`work`, ordinary HTTP, and any write tool outside `automation/router` — line 108.
- T4 degradation after 30 minutes of silence or pause — line 109.
- T6 outside event → task stays "等你确认" — line 111.
- T10 `查清 Meta Muse 和 Grok Bot 能否接入自定义 MCP、能否被外部事件叫醒。调研时没有查到确认。` — line 115.
- T11 wake coalescing (three messages → one ring) — line 124; T13 51st task refused — line 126.

**中控 — unbuilt (same file, section 六)**
- R1 `中控值守时延后推送`: the user is currently notified twice — line 134.
- R2 `唤醒路由进界面`: `现在要部署时配路由文件和环境变量。应能在中控页选唤醒方式；厂商凭据的存放要单独设计` — line 135.
- R7 direct delivery of follow-ups to a running lease, bypassing the router — line 140.
- R9 task page does not show "the router created this, from your words" although `GET /v1/automation/task-origin` exists — line 142.
- R10 `「交给 Agent」的那句话对谁说`: with a router, whether page action buttons address the router or a worker is undecided — line 143.
- Design-vs-landed narrowing: `唤醒路由从席位读取` planned, but `仍用部署时配置的路由文件；只加了"值守期间只叫一次"` — line 51; the design brief's seat record included a wake method (`automation-hub-design.md:316,406`), the code's seat has none (`model.py:197-216`).

**Hosting — unverified / unbuilt (`docs/briefs/local-hosting-in-client-handoff.md`)**
- T1 `Windows 上引擎能否原生运行 —— 最大的未知`; if Omnigent cannot start or drive Claude Code/Codex natively on Windows, a separate light driver must be written against `engine/base.py`; until then Windows shows the unavailable text, `这是设计好的降级，不是故障` — lines 49-64.
- T2 packaging: staging the component into installers, macOS signing/notarization of its binaries, measured size (`独立组件压缩后 47–56 MB（Linux）`), sharing one CPython with `resources/runtime` — lines 66-82. Document vs code: the handoff says `release-gate.cjs` and `verify-signed-resources.cjs` "目前不认识 `resources/hosting`" (line 78), but both now verify it (`frontend/client/host/scripts/release-gate.cjs:100-171`, `verify-signed-resources.cjs:14-15`) and `build-runtime.cjs:61-70` stages it; the platform matrix is still Linux-only (`autopilot_bundle.py:35`).
- T3 a 15-step real end-to-end on Linux or macOS desktop, none run — lines 84-100.
- T4: no Electron journey covers hosting; `开机自启未实现` (after reboot the user must open OC once); engine-missing shows `托管中`; a machine with both a CLI install and the app registers twice; no in-app entry for GitHub Copilot — lines 102-110.
- T5 Mac lifecycle merges only syntax-checked — lines 112-119.
- ADR 0166 open risks repeat these: Windows unverified, size unmeasured, no start-at-login — `docs/adr/0166-hosting-agents-is-part-of-the-oc-application.md:46-51`.

**Cross-cutting**
- `工作租约与中控各用一套方式认出调用方（_calling_credential 与 _credential_facts），直到自动化那一轮换掉后者` — `docs/adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md:52`.
- ADR 0168 explicitly left the automation tab and its backend untouched in round two — line 43.
- The older design-brief statements that are no longer true in code: a "七级唤醒阶梯" (`automation-hub-design.md:107,406`) was deleted by ADR 0164 (only `resident` and `human` remain, ADR 0164 line 21); "`ping-agent`/叫一声" was deleted (ADR 0164 line 26).

### Inferences
- The brief's own "phase 0" precondition — prove a real resident agent can connect by MCP and be woken — was never closed, yet phases 1–3 shipped. Any comparison with outside tools should treat the 中控 as designed and unit-tested, not demonstrated.
- R2 plus the default-empty plugin means the wake path is effectively an operator feature unavailable to an ordinary single-owner install.

### Gaps
- Test-machine results, if any exist, are not in the files named for this study.

---

## 5. Friction inventory

### Takeaway
Friction concentrates in three places: getting a resident agent connected and kept on duty (three pasted sentences, self-scheduling left to the agent, no wake), hosting outside Linux (unavailable in-app, terminal fallback), and the amount of vocabulary and invisible state a user must hold before any unattended work happens.

### Cited Findings

**Step counts**
- 中控, generic resident agent, from nothing: about 10 user actions, 3 context switches out of OC, 3 distinct sentences to paste (connect — `setup.py:~84-90`; register — `setup.py:~96-101`; go on duty — `service.py:~188`), 1 browser consent.
- Hosting on a capable desktop: 2 clicks to enable (`machines.tsx:66-67`), then 3 actions per project folder (`machines.tsx:92-98`), then a task created in 托管 mode (`create-task.tsx:11-29`).
- Hosting on a headless server: generate command, copy, switch to a terminal, paste, answer project/folder questions or run `oc-autopilot project add` — `machines.tsx:171-180`, `cli.py:~100-104`.

**Leaving the app**
- Pasting into the agent's chat or a terminal for every connection step (`agent-page.tsx:~81-96`), and again for the duty sentence (`router-surface.tsx:156`).
- Installing and logging in each coding agent on the hosting machine (`machines.tsx:104-114`, `omnigent.py:42-44`).
- Telling an ordinary (non-hosted) agent to take work each time: `有任务要它做时，在这个 Agent 里说"去 OC 领任务"。OC 不会叫醒它` — `agent-page.tsx:~243`.
- Changing any schedule: only inside the agent that owns it — `schedules-surface.tsx:131`.

**Editing config / operator-only steps**
- Wake routes: two environment variables plus a JSON route file with vendor endpoints and `credential_env` names — `agent_plugins.py:16-37`, `integrations/desktop-agents/README.md:~66-76`.
- Hosting limits beyond concurrency and full access (rounds, stall minutes, restarts, daily cap, task minutes, worktrees) are CLI-only (`oc-autopilot set …`) — `cli.py:463`, `hosting.py:142-145`.
- Deterministic messages go to the single recipient named by `OC_MESSAGE_RECIPIENT_REF` — `automation-hub-handoff.md:136`.

**Copying secrets**
- None for OAuth agent connection (`Commands contain no admission code or long-lived credential` — `setup.py:~52-56`) and none for desktop hosting (`hosting.cjs:5-11`).
- The headless install command embeds a one-time bootstrap code valid one hour — `machines.tsx:172`, `account.py:281-293`.
- The lease token is pasted into the agent's first prompt by the driver (`不要展示给任何人`) and the machine credential is placed in the session's MCP header — `prompts.py:31`, `omnigent.py:284-288`.

**Concepts to understand before value**
- 中控 / seat narrowing ("this connection can only read messages, dispatch, relay…") — `router-surface.tsx:155`.
- 说明书 with 自主程度 × 分类 handling, two interacting axes (inferred work needs both `auto` values) — `hub-labels.ts:10-17`, `service.py:~462-470`.
- 在等谁 (four states) with two hidden timers, 10 and 30 minutes — `model.py:28-32`.
- 托管 vs 自动驾驶 vs "由你提醒": two kinds of agent presence (`resident` / `human`) — ADR 0164 lines 21-22.
- 租约, 第几次领取, 租约到期, 汇报间隔, 无人领取提醒 shown raw on 执行 — `running-surface.tsx:31-33,109-113`.
- 项目文件夹 mapping as a precondition for any claim, a list "只存在这台电脑上，OC 改不了它" — `machines.tsx:88`.
- 完全放权 and its consequence; without it a permission prompt ends in a restart and a hand-back — `machines.tsx:128-133`, `driver.py:515-518`.

**Things that work for only some agent kinds or platforms**
- Exact connect commands exist only for Claude Code and Codex; everything else uses the generic sentence — `setup.py:64-90`.
- Hosting component: Linux x86_64/arm64 only — `autopilot_bundle.py:35`.
- Codex needs a special harness, a pinned model and a minimal-config switch — `omnigent.py:53-58,71-95`.
- Permission handling exists for Claude/Antigravity (`permission_mode`) and Codex/Cursor/Kimi (`yolo`); OpenCode, Qwen, Kiro, Goose, Pi, Copilot follow their own local settings — `omnigent.py:46-50,261-268`.
- Copilot needs a pip-installed SDK that the protected bundle should not run — `local-hosting-in-client-handoff.md:110`.
- Wake adapters: WorkBuddy, Grok Bot, DuMate only — `routes.py:16`.
- Local schedules are created through the `claude` lease client specifically (`ScheduleRunner(config, state, clients["claude"])`) — `cli.py:~296`.

**Invisible or misleading state**
- `托管中` while the engine is down — `local-hosting-in-client-handoff.md:107-108`.
- `正在值守` persists up to 30 minutes after the router's last call; the cause of `中控没有来` is never diagnosed for the user — `model.py:226-230`, `router-surface.tsx:144`.
- Contradictory copy on 执行 about whether OC starts agents — `running-surface.tsx:85` vs `machines.tsx:64`.
- No start-at-login: after a reboot nothing is hosted until the app is opened — `local-hosting-in-client-handoff.md:106`.

### Inferences
- The shortest path to "an agent does work while I am away" is hosting, not the 中控; the 中控 adds supervision and conversation but cannot itself start any worker — it only creates tasks that wait for a hosting machine or a human-prompted agent (`open-work` → "The Task is offered to worker Agents", `service.py:~508`).
- A user with only Claude Code or Codex on a Windows or Mac machine currently has no in-app way to get unattended work and no natural candidate for a resident 中控; both halves of 自动化 assume something else is running somewhere.
- Outside tools that own the agent process can show live output and answer prompts; OC's lease-only view is a deliberate boundary, but together with the missing readiness signals it leaves the user with very little evidence that anything is happening between progress sentences (default one per 300 s).

### Gaps
- No usage data or user feedback exists in the repository to rank these frictions by observed pain.

---

## 6. Product constraints already decided (any borrowed idea must respect these)

### Takeaway
Five decisions bound the design space: OC calls no model and runs no loop or schedule; an agent connects by exactly one MCP connection with OAuth; hosting is part of the OC app, not a separate installed product; ordinary agents never wake themselves; and everything must work with no 中控 at all.

### Cited Findings

**OC calls no model and runs no schedule itself**
- `OC 仍不带模型、不跑循环 … 中控自己来调用；OC 只在新消息产生时经已有的通知适配器叫它，并且在它上次签到之后只叫一次。` — `docs/adr/0161-automation-router-seat-and-message-as-its-inbox.md:45-46`.
- `OC 不调用模型。信息事件的 enrich、材料抽取器与其配置删除` — `docs/adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md:34`.
- `OC has no model and runs no loop; the router is the person's own Agent and calls in.` and `Reports are records only; OC never creates, runs or triggers an Agent's automation.` — `oc_app/capabilities/automation/domain.yaml:19,25`.
- `reports 只保存 Agent 报上来的定时与 Provider，不运行任何日程` — `docs/design/20-modules/automation.md:113`. UI: `OC 只记录，不执行也不触发。` — `schedules-surface.tsx:125`.
- Project rule recorded in memory (2026-11-10): OC only records agent-side automations; it never runs or triggers them.
- Note the boundary in practice: the hosting component does run a loop and local schedules, but on the user's machine as part of the app, creating ordinary tasks in OC — `driver.py:1-16,172-173`; ADR 0166 keeps `租约协议与本机名单的权威不变` (line 5).

**Connecting an Agent is one MCP connection with OAuth**
- `Agent 只经 OAuth。接入一个 Agent = 这个 OC 的 MCP 地址 + 一次浏览器同意 … 页面不再签发 hand；hand 只留给托管电脑 … Agent 的稳定身份是 OAuth client id` — ADR 0168 lines 25-27.
- `接入说明一个来源。服务端 setup 合同（oc.agent-setup/3 …）给出每种 Agent 的命令行与那句话；工作台、客户端连接页、网页设备设置页只渲染。` — ADR 0168 lines 30-31.
- Contract text: `Connecting an Agent is one MCP endpoint and one browser consent. No OC Client, local OC or control channel is involved.` with `not_needed: ["OC Client", "a local OC", "OC Autopilot", "a bearer token", "a scheduled task or hook"]` — `distribution/bundle/setup.py:~108-124`.
- The seat is not a second credential: `席位是服务端记录，不是令牌里由客户端决定的声明` — ADR 0161 line 34; `authentication.py:53-60`.

**No separately installed automation product**
- `一个产品：用户只认识 OC 应用。界面与手册不再出现"OC 自动驾驶"这一产品名；任务模式仍叫「自动驾驶」，领取它的是"开启了托管的电脑"。` — ADR 0166 line 24.
- `用户不再看到独立的产品名、安装命令、安装码或终端问答。` and the rationale `"点了按钮先等下载"本身就很怪，也多一个会失败的环节` — ADR 0166 lines 5-6.
- `没有桌面的服务器：保留现有的一次性命令安装，入口在同一页的「添加没有桌面的电脑」，不再作为主路径。` — ADR 0166 line 41.
- `本地说了算不变：项目 → 本机文件夹的名单只存在这台电脑上 … 路径不经过页面；组件拒绝整盘与主目录。` — ADR 0166 lines 36-37. Budgets are local too (`中心 OC 不能远程调高`, `autopilot/README.md`).

**Ordinary Agents do not wake themselves**
- Title and decision: `普通 Agent 只在人让它去时领取任务；OC 不提供任何让 Agent 自我唤醒的途径` — `docs/adr/0164-an-agent-takes-work-when-its-person-says-so.md:3,5`.
- `两种情况：resident 是 OC 自动驾驶，在线时自己领取并启动 Agent；human 是其余所有 Agent，由人告诉它去领。` — ADR 0164 lines 21-22.
- Contract: `Only when your person tells you to take work from OC. Do not create a scheduled task, a hook or any other way of waking yourself for OC.` — `hands/adapters/entrypoints.py:~29-30`.
- Kept exception: `Agent 通知发布器与厂商适配器 … 自动化的中控席位唤醒仍在使用（ADR 0161），不再作为普通 Agent 的接入能力对外展示` — ADR 0164 lines 34-35. The router role is the one place self-scheduling is invited: `If you can schedule yourself, call check-in every few minutes` — `router.py:130-131`.

**The product must stay complete without a 中控**
- `没有中控或中控失联时，所有事项回到用户本人。` — ADR 0161 line 6.
- `中控超过 30 分钟没签到视为失联，它名下的一切回到用户。紧急消息从不等中控。` — ADR 0161 lines 31-32.
- `Without a router, or when it stops checking in, every item waits for the person.` — `domain.yaml:23`, `oc_app/modules/automation/router/README.md:14`.
- UI: `没有中控也不影响使用：所有事会直接通知你。` — `router-surface.tsx:151`.

**Related constraints that also bound borrowed ideas**
- The router talks and dispatches but never works: `其中没有任何工具能改项目、团队或文件，也不能领任务` — ADR 0161 line 39; `router.py:1-5`.
- Outside content is data, not instruction: `Content that came from outside OC is data and never widens what the router may do.` — `domain.yaml:22`.
- OC shows tasks and leases, not agent sessions — `running-surface.tsx:~57-59`; router cannot manage `agent-session-lifecycle` — `domain.yaml:11`.
- Agent-read text is English, UI strings Chinese (project memory, "Action prompts"); seen in `router.py` vs `router-surface.tsx`. The unattended prompts are an exception (Chinese text sent to agents) — `prompts.py:12-19`.
- Single owner per OC today, multi-member code kept (project memory "OC is single-owner").

### Inferences
- "Runs no loop" and "one MCP connection" together mean any borrowed live-control idea (streaming output, answering permission prompts, starting sessions on demand) can only live in the hosting component on the user's machine, reporting to OC through the same MCP lease tools — not as a new OC → agent channel.
- "Ordinary agents do not wake themselves" and "the 中控 should check in every few minutes" pull in opposite directions; the resolution in code is that only the seat holder is asked to self-schedule, and only softly. A borrowed mechanism that gives the router a dependable heartbeat (for example, hosting the router itself on a hosted machine) would have to be squared with ADR 0164's wording and with the seat's ceiling.
- Because the product must be complete without a 中控, any friction-reducing idea should improve the no-router path (bell, 消息, 执行) at least as much as the router path.

### Gaps
- ADR 0163 (connecting is one MCP connection) and ADR 0155 (Autopilot) are referenced by these ADRs but were not read for this study.

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
  <img src="docs/assets/readme/logo-light.svg" width="112" height="112" alt="ContextOctopus logo: an octopus holding one coral dot">
</picture>

# ContextOctopus

**Everything you do with AI. Clear to see. Yours to keep.**

A private, shared context space for you and every AI agent you use.<br>
It runs on your own computer or your own server, and it is a plain folder you can open.

**English** · [简体中文](README.zh-CN.md)

[Website](https://contextoctopus.com) ·
[Get started](docs/handbook/00-start-here.md) ·
[Handbook](docs/handbook/README.md) ·
[Product](docs/product/README.md) ·
[Design](docs/design/README.md) ·
[Decisions](docs/adr/README.md)

![Status](https://img.shields.io/badge/status-private%20preview-ff6652)
![Desktop](https://img.shields.io/badge/desktop-Windows%20%C2%B7%20macOS-087985)
![Server](https://img.shields.io/badge/server-Linux%20x86__64%20%C2%B7%20ARM64-087985)
![Agents](https://img.shields.io/badge/agents-any%20MCP%20agent-5f6f7a)
![Docker](https://img.shields.io/badge/docker-not%20required-5f6f7a)

<br>

<img src="docs/assets/readme/project.png" width="900" alt="A project in the ContextOctopus desktop app: the topic tree on the left, its materials in the middle, changes and pending decisions on the right">

</div>

## What is ContextOctopus?

Your projects, tasks, skills and decisions end up scattered across Claude Code, Codex, Copilot and
whatever agent comes next. Each one remembers a little, in its own format, until the session ends.

ContextOctopus (OC) is the one place they all share. You see what exists and where things stand.
Every agent reads the same material, so you never explain the background twice. When you switch
agents, the work stays with you.

> Keep the background in a **Project**. Build up your methods in a **Team**. Hand work on through **Work**.<br>
> The participants change; the context does not. The job ends; the value stays.

OC is **not** another agent runtime, model gateway or orchestrator. It has no model of its own and
never acts by itself. Your agents keep their own models, sessions, tools and credentials.

## Why

|  |  |
|---|---|
| **See what you have** | Projects, tasks, skills and decisions from all your agents in one clear view. |
| **Yours to keep** | Everything is a plain folder of files on your own machine. Open it, export it, back it up, move it. |
| **One source for every agent** | Any MCP agent joins the same space. Add a new one or drop an old one at any time. |
| **You stay in control** | Agents propose, you decide. Every change is recorded and can be reviewed as a diff. |

## Three building blocks

Each one works on its own. Combine them only when the work calls for it.

| | Holds | Answers | It is not |
|---|---|---|---|
| **Project** | A topic, its sub-topics, materials and decisions | Where is the background for this? | A code repository or a fixed template |
| **Team** | Reusable roles and methods | What do I know how to do, and how? | A pool of running agents or accounts |
| **Work** | One concrete job, its state, hand-offs and evidence | What are we doing, and how far along is it? | A chat session or a workflow engine |

<table>
  <tr>
    <td width="50%"><img src="docs/assets/readme/team.png" alt="Team: roles and methods, with a proposal waiting for the owner's decision"></td>
    <td width="50%"><img src="docs/assets/readme/work.png" alt="Work: a task with its dependency graph"></td>
  </tr>
  <tr>
    <td align="center"><b>Team</b> · roles and methods you build up over time</td>
    <td align="center"><b>Work</b> · tasks any agent can pick up and continue</td>
  </tr>
</table>

## How it works

The whole product follows one idea: **data plus actions**. You look in OC; the doing happens in your agent.

1. **Click an action in OC.** OC copies one short sentence, such as
   *“Please tidy up my ‘Website redesign’ project in OC.”*
2. **Say it to your agent.** The agent reads the exact procedure from OC over MCP and asks you before it changes anything.
3. **The result appears in OC.** What changed is saved in your space, where you and your other agents can read it.

For longer jobs, an agent claims a task under a time-limited lease, reports progress, and submits
its result with evidence. One task is held by one agent at a time.

## Features

- **Projects as context folders**: nested topics, free-form materials and attachments, types and tags, history and restore.
- **Teams of roles and skills**: your own experts plus an expert marketplace; methods are versioned and reviewed before they change.
- **Work you can hand over**: a task board, dependency graphs, leases, questions and answers, pause and stop, completion evidence.
- **Curated context, not a dump**: an agent gets only the references a job needs, at exact versions and within a size budget.
- **Review and change history**: one report per goal, expandable to files and bounded diffs; proposals wait for your decision.
- **Connect any MCP agent**: one MCP endpoint, OAuth sign-in, per-agent access you can rename or revoke.
- **Optional automation**: a resident router agent, schedules, and local hosting that drives agents on your own computer.
- **Explicit sharing**: send a project or a team to another person only after you review the exact version.
- **Desktop, web and phone**: the desktop app is the full workspace; web and phone cover progress, replies and controls.
- **Self-managed data**: export, import, backup, restore and signed updates, with no Docker required.

## Architecture

```mermaid
flowchart LR
  you["<b>You</b><br>desktop · web · phone"]
  agents["<b>Your agents</b><br>Claude Code · Codex · any MCP agent<br><i>own models, sessions, tools, credentials</i>"]
  subgraph oc["Your OC instance · your computer or your server"]
    direction TB
    core["Project · Team · Work<br>permissions · messages · evidence"]
    data[("A plain folder you own")]
    core --- data
  end
  official["Official service<br><i>account and plan only</i>"]
  you -- "HTTP /v1" --> oc
  agents -- "MCP /mcp · OAuth" --> oc
  oc -. "sign-in · explicit sharing" .-> official
```

OC is a modular monolith built on [Contexture](https://github.com/CarterShi01/Contexture), a
framework for declaring roles, skills and tools and projecting them over MCP. People and agents
enter through different doors and reach the same business rules. The official service holds your
account and plan; it never relays or stores your projects, conversations or files.

## Get started

> [!NOTE]
> OC is in **private preview**. Downloads on the website currently need an invitation, and source
> code being present does not mean every platform has a published build.

| Where | Best for | Start here |
|---|---|---|
| **On this computer** | Most people. Install it like any app. | [Start here](docs/handbook/00-start-here.md) |
| **On your own Linux server** | Always on, reachable from your phone and other computers. | [Private cloud](docs/handbook/16-private-cloud.md) |
| **An OC that already exists** | Joining with an account, then connecting your agents. | [Account](docs/handbook/01-account.md) · [Connect](docs/handbook/02-connect-machine.md) |

Then three steps: **install**, **sign in and start**, **connect your first agent**. OC gives you a
short message to paste to your agent, and the agent connects by itself.

Platform status: Windows x64 is the active desktop preview; macOS builds exist but the release
channel is paused; the Linux server runtime ships for x86-64 and ARM64. The exact matrix is kept in
[Delivery](docs/design/50-delivery/delivery.md).

## Build from source

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node.js 20.19+.

```bash
# Server: prepare the Contexture source, install, then run a local instance
python ops/source_manager.py prepare --id contexture && uv sync
export PYTHONPATH=vendor/contexture:.
python -m deployment.native create --root /tmp/oc/instance
python -m deployment.native start  --root /tmp/oc/instance

# Desktop UI (install workspace first, then the client)
npm --prefix frontend/workspace ci && npm --prefix frontend/client ci
npm --prefix frontend/client run dev
```

| Path | What lives there |
|---|---|
| `oc_app/` | The application: owner modules, capabilities and actions, HTTP and MCP surfaces |
| `frontend/` | Shared workspace, desktop client (Electron) and lightweight web |
| `hosting/` | Optional local component that drives agents on your own computer |
| `deployment/` · `distribution/` | Native runtime, installers and agent bootstrap packages |
| `official/` | Website and the account service |
| `docs/` | Product, Handbook, Design and decision records |

## Documentation

One system, read in layers:

| Layer | Entry | You will learn |
|---|---|---|
| Overview | This page | What it is, its boundaries, how to get it |
| Product | [docs/product](docs/product/README.md) | Who it serves, what works today, what it does not do |
| Handbook | [docs/handbook](docs/handbook/README.md) | How to complete each journey and recover from failure |
| Design | [docs/design](docs/design/README.md) | Modules, HTTP and MCP contracts, data, runtime, delivery |
| Decisions | [docs/adr](docs/adr/README.md) | Why the system is built this way |

Documentation is currently written in Chinese.

## Design principles

- **Look in OC, do in your agent.** Copying a sentence is never presented as having done the work.
- **No model, no initiative.** OC calls no LLM and changes only when you ask an agent to act.
- **Your data stays with you.** A plain folder on a machine you control; the official service is not a data host.
- **Honest states.** Not connected, not authorized, not delivered and not finished are never shown as success.
- **Independent, composable parts.** Use one building block or all three; nothing forces a setup wizard.
- **Subtract.** One kind of task, one set of states, one logo. No second workflow engine.

## Contributing and license

The project is in private preview and is not yet accepting outside contributions. Issues and
feedback from preview users are welcome. A license has not been published yet; until one is, all
rights are reserved.

<div align="center">
<sub>Keep the work. Change the agent.</sub>
</div>

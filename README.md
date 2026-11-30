<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
  <img src="docs/assets/readme/logo-light.svg" width="112" height="112" alt="ContextOctopus logo: an octopus holding one coral dot">
</picture>

# ContextOctopus

**A shared context space that keeps people and agents aligned.**

Runs on your own computer or your team's central server.

**English** · [简体中文](README.zh-CN.md)

[Get started](docs/handbook/00-start-here.md) ·
[Handbook](docs/handbook/README.md) ·
[Product](docs/product/README.md) ·
[Design](docs/design/README.md) ·
[Decisions](docs/adr/README.md)

![Status](https://img.shields.io/badge/status-private%20preview-ff6652)
![Desktop](https://img.shields.io/badge/desktop-Windows%20%C2%B7%20macOS-087985)
![Server](https://img.shields.io/badge/server-Linux%20x86__64%20%C2%B7%20ARM64-087985)
![Agents](https://img.shields.io/badge/agents-any%20MCP%20agent-5f6f7a)

</div>

## What is ContextOctopus?

ContextOctopus (OC) exists to build a shared context space where people and agents stay aligned.

Agents are already capable; context is the bottleneck. Background, methods and progress are
scattered across agents, sessions and machines, and they vanish when a session ends, so people
and agents rarely work from the same understanding. OC addresses this in three ways:

- **Keep, selectively.** You decide which background, methods and results are worth keeping.
  What you keep is versioned and owned, and outlives any single session or agent.
- **Share, by permission.** The same context is available to every agent you use and to the
  people you authorize. You choose the scope explicitly; nothing is public by default.
- **Stay aligned.** People and agents work from the same facts. A different agent can pick up
  where the last one stopped, a different machine has the same background, and you can always
  see where things stand.

OC is the context layer and nothing else. It is not an agent runtime, a model gateway or an
orchestrator: it calls no model and never acts by itself. Models, sessions, tools and
credentials stay with each agent.

## Why

|  |  |
|---|---|
| **See what you have** | Projects, tasks, skills and decisions from all your agents in one clear view. |
| **Yours to keep** | Everything is a plain folder of files on your own machine. Open it, export it, back it up, move it. |
| **One source for every agent** | Any MCP agent joins the same space. Add a new one or drop an old one at any time. |
| **You stay in control** | Agents propose, you decide. Every change is recorded and can be reviewed as a diff. |

## Architecture

<div align="center">
<img src="docs/assets/readme/architecture.en.svg" width="960" alt="Architecture: you and your agents sit on different machines and each opens its own connection to your OC instance; optional automation adds a router agent and a hosted computer that drives local agents over ACP">
</div>

- **One instance, many machines.** Your agents live wherever you work: a laptop, a workstation, a
  cloud host. Claude Code, Codex, Cursor, Gemini CLI and other MCP agents each connect to your OC
  over MCP and sign in with OAuth. People use the same instance over HTTP from the desktop app,
  a browser or a phone.
- **Agents pull; OC never pushes.** An agent reads context, claims a task, reports and submits. OC
  calls no model, sets no timer and never reaches into an agent's session.
- **Optional automation, in two lines.** A *router agent* is not part of OC. It is a personal AI
  assistant you already use, such as OpenClaw: it connects over MCP like any other agent, checks
  in on a schedule and handles your messages. *Hosting* is a component of the desktop app: it
  claims hosted tasks from OC, then drives the agents installed on that same computer through the
  [Agent Client Protocol](https://agentclientprotocol.com) (ACP, over stdio). This is the only
  link where something drives an agent, and it stays inside a computer you switched on for it.
- **Your data, your machine.** The instance keeps everything in a plain folder you own. The
  official service handles accounts, access management and shared content; nothing you have not
  explicitly shared leaves your instance.

OC is a modular monolith built on [Contexture](https://github.com/CarterShi01/Contexture), a
framework for declaring roles, skills and tools and projecting them over MCP. People and agents
enter through different doors and reach the same business rules.

## Three building blocks

> Keep the background in a **Project**. Build up your methods in a **Team**. Hand work on through **Work**.<br>
> The participants change; the context does not. The job ends; the value stays.

Each one works on its own. Combine them only when the work calls for it.

| | Holds | Answers | It is not |
|---|---|---|---|
| **Project** | A topic, its sub-topics, materials and decisions | Where is the background for this? | A code repository or a fixed template |
| **Team** | Reusable roles and methods | What do I know how to do, and how? | A pool of running agents or accounts |
| **Work** | One concrete job, its state, hand-offs and evidence | What are we doing, and how far along is it? | A chat session or a workflow engine |

<p align="center">
  <img src="docs/assets/readme/team.png" width="900" alt="Team: roles and methods, with a proposal waiting for the owner's decision"><br>
  <sub><b>Team</b> · roles and methods you build up over time</sub>
</p>

<p align="center">
  <img src="docs/assets/readme/work.png" width="900" alt="Work: a task with its dependency graph"><br>
  <sub><b>Work</b> · tasks any agent can pick up and continue</sub>
</p>

<p align="center">
  <img src="docs/assets/readme/project.png" width="900" alt="Project: the topic tree, its materials, changes and pending decisions"><br>
  <sub><b>Project</b> · a topic with its materials and decisions</sub>
</p>

## Features

- **Projects as context folders**: nested topics, free-form materials and attachments, types and tags, history and restore.
- **Teams of roles and skills**: your own experts plus an expert marketplace; methods are versioned and reviewed before they change.
- **Work you can hand over**: a task board, dependency graphs, leases, questions and answers, pause and stop, completion evidence.
- **Connect any MCP agent**: one MCP endpoint, OAuth sign-in, per-agent access you can rename or revoke.
- **Optional automation**: a resident router agent, schedules, and local hosting that drives agents on your own computer.
- **Explicit sharing**: send a project or a team to another person only after you review the exact version.
- **Desktop, web and phone**: the desktop app is the full workspace; web and phone cover progress, replies and controls.
- **Self-managed data**: export, import, backup, restore and signed updates.

## Get started

> [!NOTE]
> OC is in **private preview**. Downloads on the website currently need an invitation, and source
> code being present does not mean every platform has a published build.

| Where | Best for | Start here |
|---|---|---|
| **On your own computer** | Most people. Install it like any app. | [Start here](docs/handbook/00-start-here.md) |
| **On your team's central server** | Always on, shared by several computers, phones and people. | [Private cloud](docs/handbook/16-private-cloud.md) |
| **An OC that already exists** | Joining with an account, then connecting your agents. | [Account](docs/handbook/01-account.md) · [Connect](docs/handbook/02-connect-machine.md) |

Then three steps: **install**, **sign in and start**, **connect your first agent**. OC gives you a
short message to paste to your agent, and the agent connects by itself.

Platform status: Windows x64 is the active desktop preview; macOS builds exist but the release
channel is paused; the server runtime (Linux) ships for x86-64 and ARM64. The exact matrix is kept in
[Delivery](docs/design/50-delivery/delivery.md).

## Repository layout

| Directory | What lives there |
|---|---|
| `oc_app/` | The application itself: the Project, Team, Work and Automation modules, their actions, and the HTTP and MCP surfaces |
| `frontend/` | What people see: the shared workspace, the desktop client and the lightweight web and phone view |
| `hosting/` | The optional local component that claims hosted tasks and drives agents over ACP |
| `hands/` | The agent directory: how each supported agent connects to OC and how it is started when hosted |
| `distribution/` | The bootstrap that connects an agent's host to OC, as a reversible file transaction |
| `deployment/` | The native runtime for your own computer or a central server: install, update, backup and restore |
| `storage/` | Where OC keeps data: files, history, export, import and recovery |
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
- **Your data stays with you.** A plain folder on your own computer or your team's central server; the official service is not a data host.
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

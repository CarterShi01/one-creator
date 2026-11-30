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
- **Connect any MCP agent**: one MCP endpoint, OAuth sign-in, per-agent access you can rename or revoke.
- **Optional automation**: a resident router agent, schedules, and local hosting that drives agents on your own computer.
- **Explicit sharing**: send a project or a team to another person only after you review the exact version.
- **Desktop, web and phone**: the desktop app is the full workspace; web and phone cover progress, replies and controls.
- **Self-managed data**: export, import, backup, restore and signed updates.

## Architecture

<div align="center">
<img src="docs/assets/readme/architecture.en.svg" width="960" alt="Architecture: you and your agents sit on different machines and each opens its own connection to your OC instance; optional automation adds a router agent and a hosted computer that drives local agents over ACP">
</div>

- **One instance, many machines.** Your agents live wherever you work: a laptop, a workstation, a
  cloud box. Each one opens its own connection to your OC over MCP and signs in with OAuth. People
  use the same instance over HTTP from the desktop app, a browser or a phone.
- **Agents pull; OC never pushes.** An agent reads context, claims a task, reports and submits. OC
  calls no model, sets no timer and never reaches into an agent's session.
- **Optional automation, in two lines.** A *router agent* is one resident agent that checks in on a
  schedule and handles your messages. *Hosting* is a component of the desktop app: it holds an
  outbound wake stream to OC, claims hosted tasks, and then drives the agents installed on that
  same computer through the [Agent Client Protocol](https://agentclientprotocol.com) over stdio.
  This is the only place where something drives an agent, and it happens locally, on a computer
  you switched on for it. Permission questions come back to you as messages.
- **Your data, your machine.** The instance keeps everything in a plain folder you own. The
  official service holds your account and plan; it never relays or stores your projects,
  conversations or files.

OC is a modular monolith built on [Contexture](https://github.com/CarterShi01/Contexture), a
framework for declaring roles, skills and tools and projecting them over MCP. People and agents
enter through different doors and reach the same business rules.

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

## Repository layout

| Directory | What lives there |
|---|---|
| `oc_app/` | The application itself: the Project, Team, Work and Automation modules, their actions, and the HTTP and MCP surfaces |
| `frontend/` | What people see: the shared workspace, the desktop client and the lightweight web and phone view |
| `hosting/` | The optional local component that claims hosted tasks and drives agents over ACP |
| `hands/` | The agent directory: how each supported agent connects to OC and how it is started when hosted |
| `distribution/` | The bootstrap that connects an agent's host to OC, as a reversible file transaction |
| `deployment/` | The native runtime for a computer or a Linux server: install, update, backup and restore |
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

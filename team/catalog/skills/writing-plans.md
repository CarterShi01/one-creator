---
name: writing-plans
description: Use BEFORE implementing any non-trivial change (3+ files, a new subsystem, an architectural decision, or anything where the design isn't obvious). Write a concrete implementation plan first, post it to the kanban card, and only then delegate the build. Restores design rigor without a separate architect profile.
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [planning, software-development, design]
---

# writing-plans

## When to use
- Any task touching **3+ files**, a **new subsystem/module**, a **schema/interface/contract**, or where there's a real **design choice** (more than one sensible approach).
- Skip for a one-line fix or an obvious single-file change — don't manufacture ceremony.

## What it does
A plan, not an implementation. You **do not edit project files** here except to write the plan (and post it to the kanban card). The plan is what makes the build delegable to a hand (Claude Code/Codex) without it guessing.

## How to write the plan
1. **Restate the goal + acceptance criteria** (one or two lines: "build X; done when Y is verifiable").
2. **State assumptions + the design choice**: "I'm assuming A; the options were B vs C; I pick C because …". If a choice is the founder's (irreversible/scope/UX), flag it and escalate to CTO instead of deciding.
3. **Interfaces/contracts first**: the function/endpoint/data shapes other parts depend on — before any implementation detail.
4. **Bite-sized steps (2–5 min each)** with **exact file paths** and, where it removes ambiguity, **full code snippets** (not pseudo-prose). Order them so each step is independently verifiable.
5. **Verification per step**: the exact command/check that proves it (test name, `curl`, build). Acceptance must be a concrete check, not "it works".
6. **DRY + YAGNI**: reuse what exists; build only what the task needs; no speculative abstraction.

## monge-ai notes
- For text/encoding/shaping/transliteration work, the plan must name the **golden-test check** and route the result past the **mongolist** gate (传统≠西里尔; standard Unicode vs Menksoft; server-side vertical).

## Procedure (kanban)
1. `kanban_show()` — read task + parent + project `AGENTS.md`.
2. Write the plan per above; **post it as a kanban comment on the card** (the plan is the design record).
3. Delegate the build via `choose-engine` / `claude-code`, passing the plan as the handoff contract.
4. If the plan reveals the work is bigger than one card, split it (`kanban_create` with real `parents`).

## Verification
A reviewer (or the founder) can read the plan and predict exactly what files change and how each step is checked — before any code is written.

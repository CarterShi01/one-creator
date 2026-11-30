---
doc: design
title: "OC action writing guide"
status: current
summary: "An action is a procedure a person hands to their own Agent with one copied sentence; this guide sets how its five texts are written, where an action sits, how consent is obtained, with a template and a review checklist."
canon_ref: interfaces
last_reconciled: "2026-11-26"
owns: []
---

# OC action writing guide

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

A person using OC knows a few simple operations: press a button, copy one sentence, say it to their own Agent.
The Agent uses that sentence to fetch a procedure from OC, reasons with its own model, and calls OC's Tools.
OC has no model and starts no Agent, so the procedure text is the only place where OC shapes what an Agent does:
how material is kept, when the person is asked, what must never be written. This guide is for whoever adds or
changes an action.

An action is declared in `oc_app/capabilities/<module>/actions.py`; its procedure is
`actions/<name>.md` beside it; the opening shared by all actions is `ENTRY` in `oc_app/capabilities/actions.py`.
An action is served as a [Skill](../glossary.md#skill) under its module's [Role](../glossary.md#role);
see [Runtime and Architecture MCP](mcp.md) and [HTTP](http.md) for the protocol and the catalog.

## 1. Languages

Everything an Agent reads is English: `ENTRY`, every procedure, every `description`, and the instructions and
descriptions of the Roles, Skills and Tools around them. Code comments are English.

What the client shows stays Chinese: `title`, `hint` and the `sentence` the person copies.

The person may speak any language. `ENTRY` tells the Agent to talk to the person in the person's language and
to write content into OC in the language the person and the existing material use. A procedure therefore
describes what to tell the person; it does not script the words. A button the person should press next is named
by its Chinese title, because that is what they see, followed by the ref: the 合并 button (`project/merge`).

## 2. The five texts of an action

| Text | Who reads it, when | What it says | Limit |
|---|---|---|---|
| `title` | the person, scanning the ribbon | what they get | Chinese, at most 8 characters |
| `hint` | the person, deciding whether to press | what the Agent will do, where things land, where the person says yes | Chinese, one or two sentences, at most 60 characters |
| `sentence` | the person copies it; it is the first thing the Agent reads | the action's ref, the object, the result wanted | Chinese, one line, at most 60 characters, contains the ref |
| `description` | the Agent, on the module's routing cards | what the action is, whether it writes, how a change takes effect | English, one sentence |
| procedure (`.md`) | the Agent, after opening the action | steps, and the reference those steps consult | English, one screen |

`ENTRY` and the shared writing-objective protocol in
`oc_app/capabilities/change_operation_guidance.py` are prepended to every procedure.
A procedure does not repeat them.

## 3. Pointers: the sentence and the routing card

Before an Agent reads a procedure, all it has is the sentence and the routing card. Both are pointers: their
wording, not the procedure behind them, decides whether the Agent fetches the procedure and which one. A good
procedure behind a vague pointer does not run.

- Put the ref in the first half of the sentence. The ref is the trigger: `请用 OC 的 project/save，……`.
- The sentence names the object and the result. Steps belong to the procedure.
- Leave a blank to fill (`项目：＿，时间：＿`) only when the scope must come from the person. Whatever the Agent
  can look up gets no blank.
- The routing card leads with the verb and the object, then states the boundary: `read only`,
  `as a draft the person decides on`, `after the person approves`. The boundary is how the Agent knows whether the
  action changes anything.
- One trigger per case. Synonyms that name one case are one case written twice; keep one.
- The routing card carries no background the procedure already has.
- `hint` is for the person: it speaks of what they can see (this project, the 待决定 panel on the Team page).

## 4. The procedure

### 4.1 Steps and reference

A procedure holds two kinds of content. Steps are what the Agent does, in order. Reference is what a step
consults: rules, formats, criteria.

1. Open with one or two lines: what the action produces, where it lands, what it leaves alone. A read-only
   action starts with the words `Read only.`
2. Then numbered steps, in this order: read, judge, show the person, write, close.
3. Reference used by one step sits in that step. Reference that several steps share, or that is long (a draft's
   YAML format), gets its own section after the steps, and the step that needs it names the section.

Each piece of content sits on one of three tiers, by how soon the Agent needs it:

- step in the file: done on every run;
- reference in the file: may be consulted on every run;
- disclosed reference: needed on some branches only. It lives in another Skill or in a Tool's own description,
  and the procedure keeps a pointer (`Open work/planning/plan-work and follow it`).

Keep too much in the file and the steps drown; push too much out and the Agent lacks what it needs. Decide by
branch: what every branch needs stays, what only some branches reach goes behind a pointer.

Keep a concept's definition, rules and exceptions together under one step or heading.

### 4.2 Every step ends on a completion criterion

Write each step until the Agent can tell done from not done. Two properties make the criterion work:

- Checkable. "Understand the request" is not checkable. "Purpose, name and parent each have an answer" is.
- Demanding. "List the problems" asks little. "Every item names the page or Task it comes from; drop what has no
  source" asks for the digging that is not written as its own step.

A vague bound lets the Agent stop early and move to the steps it can see ahead. Sharpen the bound first; split
the action in two only if it stays vague.

A procedure also says where it ends early: when the object is missing, when nothing qualifies, when the person
declines. Write `stop` at that point.

### 4.3 Wording

- Fixed words. One meaning, one word, throughout, chosen from words an Agent already knows: `source`,
  `current page`, `draft`, `preview`, `read only`, `for the person to decide`, `nothing worth keeping`. A second
  wording reads as a second thing.
- State the target, not a list of bans. "Prefer adding to an existing page" works better than "do not create
  duplicate pages": a ban brings the banned behaviour into context. Keep bans for hard boundaries (no secrets, no
  approving for the person) and pair each with the target.
- The Agent is `you`; the human is `the person`.

### 4.4 Pruning

- One meaning lives in one place. Shared rules live in `ENTRY`; what a parameter means lives in the Tool's
  description; work another action owns gets one pointing line (`leave duplicates to project/merge`).
- Do not copy what the Agent can look up. Write what it cannot find: the unwritten convention, the reason, the
  trap (`an automatic Task cannot be moved to done by you; OC refuses`).
- Test every sentence: if it were deleted, would the Agent act differently? If not, delete the whole sentence.
  "Check carefully" and "keep quality high" are obeyed by default and say nothing.
- When a procedure exceeds one screen: delete first, then push branch-only content behind a pointer, and split
  only as a last resort.

### 4.5 One writing objective, one explicit Operation

For already-authorized Project [Resource](../glossary.md#resource) writes, the shared protocol opens `account` and uses
`begin-change-operation`, `apply-change-operation` and `finish-change-operation`. Keep the returned
`operation_id` explicit on every call and use a distinct `mutation_key` for each intended write. A
transport retry repeats the exact key and arguments; a changed payload or refreshed CAS baseline is
a new call. Finish on failure paths too, retaining committed effects as partial rather than claiming
rollback or complete success. Read-only actions do not begin an Operation.

The protocol text rides only on the three Roles that own or reach these writes (`agent`, `project`,
`project/resource`) and on an action whose own procedure calls `project/resource/write` or
`project/resource/append`. Every other action carries just `ENTRY` and its procedure: when it does
need to write Project Resources it opens `project` and reads the protocol there.

An Operation is neither an approval nor an Agent session. Merely beginning one does not attach later
standalone `project/resource/write` or `append` calls, and no time window or MCP metadata is assumed to
carry the association. Examples use `notes/decision.md` or `resources/overview.md`. The original
standalone writing Tools remain compatible single-call paths.

The shared authorization contract is objective-level: the person's request authorizes its stated scope within their existing access. In-scope recoverable edits do not ask for per-file or per-version
approval or print every intermediate full text. Missing authorization, scope expansion, irreversible
effects and explicit owner/action-specific consent still stop first. A factual report never replaces
Team governance, session-archive acceptance or the person's final sharing Send.

The new wrapper intentionally exposes owner-controlled `move` and recoverable `trash` inside the
editable `notes/` and `resources/` collections, with the current source etag. Trash preserves file
content versions for authorized restore; it is not arbitrary-path or permanent deletion. Do not retain
the old blanket claim that OC has no deletion-related Tool. An individual action may remain stricter:
if its procedure leaves moves or recycling to the person, the shared capability does not widen that
action's consent. Team definition governance and sharing's human final Send are unchanged.

Committed-failure receipts explicitly say `ok: false`, `committed: true`, `retry_safe: false`.
Read the Operation and owner state before deciding what remains; do not blindly repeat the effect.
Server-owned synchronous multi-write use cases use the trusted public `owner_scope` context manager,
which binds the real Operation context and releases locks between owner mutations. They do not ask
an Agent to infer grouping from neighboring history entries.

## 5. OC's principles

Each row is a rule a procedure can be checked against. P1 to P7 are about what the person experiences; P8 to
P14 keep what OC holds trustworthy.

| No. | Rule | How to check |
|---|---|---|
| P1 | The person never needs to know OC's internals | Nothing the Agent is told to say to the person contains a ref, slug, etag, digest or tool name; the person is asked only for what they can name (a project, a period, a piece of work) |
| P2 | One sentence in, a plain result out | The copied sentence is enough to start; the Agent looks up facts and leaves only decisions to the person; the last step tells the person the outcome |
| P3 | Authorize the objective, report actual changes | Read the baseline and stay inside the person's authorized scope; no per-file/version approval for recoverable edits. Stop for missing access, scope expansion, irreversible effects or an explicit owner/action consent gate |
| P4 | Add to what exists before creating | A read of what exists comes before any creation; an existing page, member or Task is extended when it fits |
| P5 | Every kept conclusion points to its source | Each item kept names the session, Task or page it comes from; an item with no source is dropped |
| P6 | Nothing rather than padding | The procedure says what to do with an empty result: tell the person there is nothing worth keeping, and stop |
| P7 | Never settle a contradiction for the person | On conflicting material the procedure has the Agent show both sides with their sources and wait |
| P8 | No secrets, no transcripts | Passwords, keys, tokens, system prompts, tool output and full conversations never enter OC; a session keeps a summary and distilled results |
| P9 | Say where things landed and what is left | The closing step names each page, Task and draft, where in OC the person sees it, and what the person still has to do |
| P10 | A read-only action says so first | The procedure starts with `Read only.` and the routing card contains `read only`; `check_actions` requires the two together |
| P11 | Name only what is used and can be verified | Every Tool of the action's own module that the procedure names is in `uses`, and every `uses` entry is named; another module's Tool is named by full ref after `open <module>`; every ref exists; `check_actions` enforces all of this. No claim the Tools' results cannot confirm |
| P12 | Report a refusal, never work around it | When OC refuses (content changed, no permission, state not allowed) the Agent reports the reason; it does not reach the same effect with another Tool |
| P13 | The person sets the scope | A batch action handles only the scope the person names; with no scope it asks, and never assumes "everything" |
| P14 | OC runs nothing and triggers nothing | No procedure promises that something happens later by itself; schedules and reminders belong to the Agent's side or the person |

P1, P3, P8, P9, P12 and the owner/CAS boundary for recoverable Project recycling are stated in `ENTRY`.
A procedure writes only where it differs; a stricter suggest-only action remains suggest-only.

## 6. Where an action sits and how consent is obtained

**An action sits on the page where its result lands.** Project material: the Project
page. Tasks: the Work page. Team abilities: the Team page. The Agent page holds only actions whose object is the
session itself. That gives the person two moments:

| Moment | What the person knows | Action |
|---|---|---|
| In a live conversation, knowing where things belong | the destination | Project page 记下对话 (`project/save`), Team page 沉淀能力 (`team/capture`), Work page 规划 (`work/plan`) |
| The conversation is over and should be put away | only "this session" | Agent page 归档当前对话 (`agent/archive-session`): the Agent sorts what the conversation produced into project material, reusable methods and things to do, and after agreement the results land in Project, Team and Work |

扫描 Session (`agent/organize-sessions`) only discovers bounded candidates. 归档当前对话 handles the live conversation; a scanned candidate or explicit batch selection prepares independent reviewed archive plans.
It handles only the scope the person names.

Where consent is given depends on where the content comes from and where it goes:

| Case | Where the person agrees | Then |
|---|---|---|
| The source is the current conversation; the target is Project material or Tasks | in the conversation, after seeing the full content | the Agent writes |
| Batch or backfill (the person is not looking at those conversations) | in the conversation for the list, then item by item in OC's 待决定 panel | OC writes on approval |
| Any Team change | in the conversation for the draft, then on the Team page's 待决定 panel | it takes effect when accepted |

**An action that turns the current conversation into OC content records the session when it has written.** It
calls `agent/record-session` with a title, one line, and one output per thing written (page, Team draft, Task).
The Agent page's session list then shows what a session produced. A session record holds a summary and pointers,
never the conversation. Several actions used in one conversation pass the same `session_key`, so their outputs
join one record.

## 7. Procedure template

```markdown
# <What the action produces, in a few words>

<What it produces, where it lands, what it leaves alone. A read-only action starts with "Read only.">

1. <Read: which Tools read what. What to do when the object is not found.>
2. <Judge: the criteria for picking, sorting or drafting. What to say on an empty result; stop.>
3. <Show the person: what each line of the list contains. What is listed "for the person to decide".>
4. <Write: after agreement, which Tool writes where. Only the failure handling that differs from ENTRY.>
5. <Close: record the session when the source is the current conversation; tell the person where each thing is
   and what is left.>

## <Name of the reference>

<The format or criteria step N consults.>
```

## 8. Review checklist

After changing an action, read it as an Agent meeting it for the first time, starting from the copied sentence:

1. From the sentence and the routing card alone, do I know which action to open and whether it changes anything?
2. After the opening lines, do I know what is produced and where it lands?
3. Can I tell for every step whether it is done? Is any bound as soft as "understand" or "tidy as appropriate"?
4. Does `check_actions` pass, so every Tool I am told to use is bound or reachable by `open <module>`?
5. Is there a sentence whose deletion would not change what I do? Anything repeated from `ENTRY`, from a Tool's
   description, or from another action?
6. Does the procedure tell me what to do with an empty result?
7. Does it tell me what to do when the object is missing, the scope is absent, or OC refuses?
8. Is there anything I am told to say to the person that contains a ref, slug or etag?
9. Does every row of section 5 hold?
10. Are `title`, `hint` and `sentence` Chinese and within the limits, and is everything else English?

Items 1, 2 and 8 are best answered by someone who has not seen the action before.

## 9. Sources and licence

The method of sections 3 and 4 (pointers, steps and reference, the three tiers, completion criteria, fixed
words, pruning) is adapted from `writing-for-agents` by Matt Pocock
(<https://github.com/mattpocock/skills>, MIT License, © 2026 Matt Pocock). Nothing is copied; it is restated
for OC's actions. Sections 1, 5 and 6 are OC's own rules.

The table lists the actions whose structure is adapted from other skills of the same repository (same licence).
The structure is borrowed; the text is written for OC's data, Tools and non-engineer users, and the procedures
carry no per-file credit.

| OC action | Structure adapted | Skill |
|---|---|---|
| `agent/archive-session`, `agent/resume` | A handoff for whoever continues: where things stand, where things are, the next step; what is already kept elsewhere is pointed to, not retold; sensitive data removed | `handoff` |
| `work/plan`, `project/plan`, `work/split` | Vertical slices: each delivers one result that can be verified by itself; blocking edges; each sized for one sitting | `to-tickets` |
| the clarifying step of `project/create`, `project/create-sub`, `team/hire`, `work/plan` | Ask every open question in one round, each with a recommended answer; look up facts, leave decisions to the person | `grilling` |
| `team/capture`, `team/capture-member`, `project/distill` | A retrospective: read the primary record, look for candidates by category, present them ordered by value | `retro` |
| `work/tidy`, `project/organize`, `project/organize-all`, `team/organize`, `automation/review` | Triage: every item gets exactly one disposition; recommend first, then wait; never re-ask what is settled | `triage` |
| `project/save` | Synthesis without interview: only what was already discussed | `to-spec` |

## Code evidence

- `oc_app/capabilities/actions.py:1`: the `Action` declaration, `ENTRY` and the declaration's own checks.
- `oc_app/capabilities/action_catalog.py:1`: the button catalog a client reads.
- `oc_app/tests/check_actions.py:1`: lengths, refs, `uses` and the action counts.
- `oc_app/capabilities/agent/sessions.py:1`: the session Tools, including `record-session`.

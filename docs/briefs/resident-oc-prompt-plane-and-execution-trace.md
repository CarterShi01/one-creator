# Resident OC Prompt Plane and Execution Trace

Status: implemented and verified

## Outcome

Resident Hermes behaves as OC's always-on assistant rather than as a second
authority. For OC questions it enters through Contexture's small model gateway,
progressively discovers the relevant business branch, and reads or changes the
authoritative OC state. Human commands remain MCP Prompts and never compete in
model discovery. Cockpit shows the resulting reasoning and tool lifecycle as an
inspectable, live trace without rendering internal tool traffic as user speech.

## Decisions carried forward

1. MCP Prompt and Tool are separate control planes. `oc/*` commands are exposed
   only through `prompts/list` and `prompts/get`; Contexture Roles under that
   command root are not a compatibility fallback for agents without Prompt UI.
   Such clients require a host-side, human-triggered adapter.
2. Contexture owns this invariant generically. `prompt_roots=` shares the
   canonical Index with normal roots but is excluded from model instructions,
   discovery, opening, and invocation, including guessed refs.
3. Hermes remains a generic reasoning host. The Resident surface keeps web,
   browser, file, terminal, code, vision/image, and OC MCP abilities because
   they are host-neutral capabilities. Hermes-native task, memory, session,
   skill, cron, and delegation systems are absent because they compete with OC
   authorities or are coupled to Hermes' own agent implementation.
4. Hermes' MCP adapter must not turn OC Prompts or Resources into model Tools.
   The OC MCP registration disables those wrappers for Hermes only; Claude Code
   and Codex registrations retain the native protocol planes.
5. The run API emits structured tool events with stable call IDs, full bounded
   arguments/results, original character counts, and truncation flags. Cockpit
   renders normal WebUI-style reasoning and expandable tool cards, adding only
   small OC labels for discover/open/invoke so progressive disclosure is easy to
   audit.
6. Native transcripts render only actual `user` and `assistant` messages. Tool
   output is visible in execution cards, never relabelled as user input.
7. Starting a new conversation immediately clears prior history/loading state
   and makes stale history requests unable to write back into the new view.

## Implementation order and gates

1. Release Contexture 0.10 with prompt-only roots and boundary tests.
2. Pin one-creator to that release and move `CommandsRole` to `prompt_roots`.
   Gate: OC discovery has no `oc` command root while every declared Prompt still
   resolves and renders.
3. Render the Resident Hermes MCP config with Prompt/Resource wrapper discovery
   disabled, then narrow the Resident toolsets and instructions.
4. Patch Hermes `/v1/runs` structured callbacks and bound trace payloads.
   Gate: start/completion events retain the same call ID and carry args/results;
   no duplicate coarse tool events are emitted.
5. Extend the current Cockpit assistant with reasoning, expandable OC-labelled
   trace cards, payload sizes/truncation, failure handling, and new-session race
   cancellation. Gate: reducer/contract tests and the existing assistant UI
   suite pass.
6. Run focused OC, distribution, Hermes-client, and Cockpit checks; update the
   generated/source locks; commit and push one-creator master. Deployment is a
   separate operational gate unless explicitly executed and verified.

## Verification completed

- Contexture: 373 tests pass; `v0.10.0` is published from the pinned commit.
- OC application: 12 native Prompts resolve while model discovery contains 14
  business roots and no `oc` command root.
- Generated MCP role map and capability manifest are current.
- Distribution bootstrap, Hermes assistant client, Hermes layout, source-lock,
  TypeScript production build, reducer contract, live trace, and new-session
  race checks pass.
- Hermes patch 0004 applies cleanly after patches 0001–0003 and both modified
  upstream Python files compile.

## Non-goals

- No second command Role is introduced for Pi, Codex, Claude Code, Cursor, or
  any other host.
- Cockpit does not invent another OC trace protocol; it consumes Hermes run
  events and decorates the known Contexture gateway calls.
- This change does not make every Hermes capability available to Resident.

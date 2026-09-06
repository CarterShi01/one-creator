# Founder Communication

This module is the durable communication authority for reports addressed to the
Founder. It owns the `FounderSignal` protocol and delivery/resolution record; it
does not own the Task, Session, Project, health, Notebook, or external fact being
reported.

V1 has two boundaries:

- trusted owner code receives a composition-bound `FounderSignalSink` and may
  publish only a registered `signal_type` for that producer;
- the Founder reads the bounded inbox through `GET /v1/founder-signals` and
  `GET /v1/founder-signal`.

The only cross-process write is the fixed Idea Factory command at
`POST /internal/v1/founder-signal-commands/idea-top3`. It accepts no producer,
type, severity, summary, refs, or arbitrary body content from the caller. There
is no generic write endpoint and no Agent Role, Skill, or Tool for this module.

Protocol changes begin in `domain/catalog.py` and `domain/model.py`; producer
trigger logic remains in the owner module's `founder_signals.py`.

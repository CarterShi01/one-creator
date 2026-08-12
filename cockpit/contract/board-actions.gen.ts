// Generated — do not hand-edit. Produced by `tools/gen-cockpit-artifacts.py` from brain's own source of truth.
// Editing this file does not change brain's behavior, it only makes the next `--check` report drift.
//
// The closed set of board write actions allowed on the public side,
// mapped from persona.py's own board-writes set (isomorphic to the
// naming used on the panel side).
//
// Three actions deliberately excluded, each a judged safety decision,
// not a gap: claim is an executing hand's own action, and a person
// claiming would race the dispatcher for the same run; sweep is a
// housekeeping primitive, not a work surface; and editing dependency
// edges means editing the execution plan itself, an entirely different
// risk tier.

export const BOARD_ACTIONS = [
  "board.block",
  "board.cancel",
  "board.comment",
  "board.complete",
  "board.reassign",
  "board.respond",
  "board.unblock",
] as const;

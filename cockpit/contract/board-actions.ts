// Human board actions explicitly published by the private Cockpit REST Host.

export const BOARD_ACTIONS = [
  "board.block",
  "board.cancel",
  "board.complete",
  "board.reassign",
  "board.respond",
  "board.unblock",
] as const;

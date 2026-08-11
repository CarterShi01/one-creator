import type { RunProjection } from "../../contract/run.js";

/** Stable deep-link key built only from Backlog board/card authority identifiers. */
export function runKey(run: RunProjection): string {
  return `${run.source.board ?? ""}:${run.source.card_id}`;
}

export function parseRunKey(value: string): { board: string; cardId: number } | null {
  const split = value.lastIndexOf(":");
  if (split <= 0) return null;
  const board = value.slice(0, split);
  const card = value.slice(split + 1);
  const strictBoard = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?\/wi_[a-z0-9][a-z0-9._-]*-[a-z0-9][a-z0-9-]*$/;
  if (board.length > 255 || !strictBoard.test(board) || !/^\d+$/.test(card)) return null;
  const cardId = Number(card);
  return Number.isSafeInteger(cardId) ? { board, cardId } : null;
}

import type { RunProjection } from "../../contract/run.js";

/** Stable deep-link key built only from Hermes authority identifiers. */
export function runKey(run: RunProjection): string {
  return `${run.source.board ?? ""}:${run.source.card_id}`;
}

export function parseRunKey(value: string): { board: string; cardId: number } | null {
  const split = value.lastIndexOf(":");
  if (split <= 0) return null;
  const board = value.slice(0, split);
  const card = value.slice(split + 1);
  if (!/^[A-Za-z0-9._~-]{1,128}$/.test(board) || !/^\d+$/.test(card)) return null;
  const cardId = Number(card);
  return Number.isSafeInteger(cardId) ? { board, cardId } : null;
}
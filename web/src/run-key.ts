import type { RunProjection } from "../../contract/run";

/** Stable deep-link key built only from Hermes authority identifiers. */
export function runKey(run: RunProjection): string {
  return `${run.source.board ?? ""}:${run.source.card_id}`;
}
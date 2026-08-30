/**
 * The frontend's entry point to the contract — the real definition lives
 * in the shared contract module used by both frontend and backend.
 *
 * The panel service and the team resource service share a repo but stay
 * independent, sharing only a small amount of admission/config code. The
 * read-model contract is one of those few shared pieces: a public
 * interface across three worktrees, and it must exist as exactly one
 * copy, or frontend and backend drifting independently is exactly how a
 * sanitization boundary blurs.
 */
export type * from "../../contract/cockpit";
/** Shared Kanboard Task board and DAG presentation types. */
export type * from "../../contract/board";

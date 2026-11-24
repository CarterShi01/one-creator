"use strict";

const BUSY_MESSAGE = "另一项 OC 操作仍在进行，请等待它结束后再试。";

/**
 * Serialize access to the native runtime.
 *
 * Status is a read used by startup, restored windows and the background
 * heartbeat.  Those callers may legitimately overlap: identical status reads
 * share one result, and a status requested during a mutation waits for the
 * mutation before reading the resulting state.  A second mutation still fails
 * closed instead of being silently queued behind an operation the person may
 * need to see finish.
 */
function createRuntimeOperationGate() {
  let active = null;

  async function run(action, task) {
    if (active) {
      if (action !== "status") {
        const error = new Error(BUSY_MESSAGE);
        error.code = "busy";
        throw error;
      }
      if (active.action === "status") return active.promise;
      try { await active.promise; } catch { /* status reads the resulting state after a failed mutation too */ }
      return run(action, task);
    }

    const promise = Promise.resolve().then(task);
    const operation = { action, promise };
    active = operation;
    try { return await promise; }
    finally { if (active === operation) active = null; }
  }

  return {
    run,
    get busy() { return active !== null; },
  };
}

module.exports = { BUSY_MESSAGE, createRuntimeOperationGate };

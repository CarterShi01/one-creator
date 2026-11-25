"use strict";

/**
 * The periodic check of a browser-only (viewer) connection.
 *
 * For a viewer connection the runtime's `status` snapshot is the persisted
 * connection state plus one `/health/live` probe: phase is "ready" when the
 * OC answers and "offline" when it does not. Spawning the runtime every 30
 * seconds to learn that is costly on the person's computer, so the beat
 * probes in-process first and runs the full `status` only when the answer
 * differs from the phase already shown (or anything else is unusual). The
 * runtime stays the authority: every transition it decides is still its own
 * `status` result, and this module never invents a state.
 */
function createConnectionHeartbeat({ state, origin, busy, probe, refresh }) {
  return async function beat() {
    const current = state();
    const at = origin();
    if (!current.viewerOnly || !at || !["ready", "offline"].includes(current.phase)) {
      await refresh();
      return "refreshed";
    }
    const live = await probe(at);
    if (state() !== current || origin() !== at || busy()) return "superseded";
    if (live === (current.phase === "ready")) return "unchanged";
    await refresh();
    return "refreshed";
  };
}

/** The runtime's own liveness rule: HTTP 200 with `{ok: true, service: "oc-app"}`. */
async function probeLive(fetch, origin, { timeoutMs = 4_000 } = {}) {
  try {
    const response = await fetch(`${origin}/health/live`, {
      headers: { accept: "application/json" }, redirect: "manual", signal: AbortSignal.timeout(timeoutMs),
    });
    if (response.status !== 200) return false;
    const value = await response.json();
    return value !== null && typeof value === "object" && value.ok === true && value.service === "oc-app";
  } catch {
    return false;
  }
}

module.exports = { createConnectionHeartbeat, probeLive };

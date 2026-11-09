// A hint, never a credential: whether this browser was signed in to the official
// account the last time it looked. It only decides whether the introduction waits
// for the real answer before it appears.
const KEY = "oc.signedIn";

export function sessionExpected() {
  try { return localStorage.getItem(KEY) === "1"; } catch { return false; }
}

export function rememberSession() {
  try { localStorage.setItem(KEY, "1"); } catch { /* optional */ }
}

export function forgetSession() {
  try { localStorage.removeItem(KEY); } catch { /* optional */ }
}

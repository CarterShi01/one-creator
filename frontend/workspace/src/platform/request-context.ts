import { CockpitApiError, apiErrorKind } from "@frontend/frontend-core";

let epoch = 0;
let account: string | null = null;
let principalRequest = 0;
let guard: (() => void) | null = null;
let checking = false;
let connectionEpoch: number | null = null;

export function requestEpoch(): number {
  if (!checking && guard) {
    checking = true;
    try { guard(); } finally { checking = false; }
  }
  return epoch;
}
export function peekRequestEpoch(): number { return epoch; }
export function requestConnectionEpoch(): number | null { return connectionEpoch; }
export function setRequestConnectionEpoch(value: number | null): void { connectionEpoch = value; }
export function setRequestGuard(value: (() => void) | null): void { guard = value; }
export function requestAccount(): string | null { return account; }
export function nextPrincipalRequest(): number { return ++principalRequest; }
export function latestPrincipalRequest(): number { return principalRequest; }
export function changeRequestContext(nextAccount: string | null): void { epoch += 1; account = nextAccount; }
export function setRequestAccount(nextAccount: string | null): void { account = nextAccount; }
export function changedRequestError(): CockpitApiError {
  return new CockpitApiError(409, apiErrorKind(409), "连接或账号已改变，请重新读取后再操作。", false);
}

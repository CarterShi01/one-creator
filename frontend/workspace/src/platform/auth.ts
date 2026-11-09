/**
 * Sign-in / sign-out navigation is owned by the hosting platform.
 *
 * The browser default navigates to the OC App session routes on the same
 * origin. A native client (desktop) replaces this with its own device-login
 * flow through `setAuthNavigator`, so no browser URL is ever assumed there.
 */
export interface AuthNavigator {
  signIn(returnTo: string): void;
  signOut(): void;
}

export function browserLoginUrl(returnTo: string): string {
  return `/v1/auth/start?return_to=${encodeURIComponent(returnTo)}`;
}

export const BROWSER_LOGOUT_URL = "/v1/auth/logout";

const browserNavigator: AuthNavigator = {
  // replace: the gate page must not stay in history, or Back would loop into sign-in again.
  signIn: (returnTo) => { window.location.replace(browserLoginUrl(returnTo)); },
  signOut: () => { window.location.assign(BROWSER_LOGOUT_URL); },
};

let navigator: AuthNavigator = browserNavigator;

export function setAuthNavigator(next: AuthNavigator | null): void {
  navigator = next ?? browserNavigator;
}

export function getAuthNavigator(): AuthNavigator {
  return navigator;
}

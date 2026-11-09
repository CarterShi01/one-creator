/** Product-entry constants for the official Account area. Promise text must match the product. */
export const PRODUCT_NAME = "ContextOctopus";
export const PRODUCT_PROMISE = "Keep the work. Change the agent.";
export const ACCOUNT_HOME_PATH = "/account";
export const PRODUCT_SITE_PATH = "/";
export const HANDBOOK_PATH = "/handbook/";

/**
 * Deep link that asks the ContextOctopus client to add (or focus) a connection
 * to one OC server. Only absolute cockpit locations have an origin to hand over;
 * legacy same-origin paths return null.
 */
export function clientConnectHref(cockpitLocation: string): string | null {
  if (!/^https?:\/\//.test(cockpitLocation)) return null;
  try {
    return `contextoctopus://connect?origin=${encodeURIComponent(new URL(cockpitLocation).origin)}`;
  } catch {
    return null;
  }
}

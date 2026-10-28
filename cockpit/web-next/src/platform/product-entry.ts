export const PRODUCT_NAME = "ContextOctopus";
export const PRODUCT_MARK = "CO";
export const APP_HOME_PATH = "/app";

export type AdmissionFragment = "bootstrap" | "invite" | "reset";

export function admissionHref(
  kind: AdmissionFragment,
  code: string,
  origin = window.location.origin,
): string {
  const target = new URL(APP_HOME_PATH, origin);
  target.hash = new URLSearchParams({ [kind]: code }).toString();
  return target.toString();
}

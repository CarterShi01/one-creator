export function switchOrigin(input: string | URL, targetOrigin: string): string {
  const source = input instanceof URL ? input : new URL(input, "https://cockpit.invalid");
  const target = new URL(targetOrigin);
  target.pathname = source.pathname;
  target.search = source.search;
  target.hash = source.hash;
  return target.href;
}

export function legacyHref(
  input: string | URL,
  legacyOrigin = import.meta.env.VITE_LEGACY_ORIGIN ?? "https://oc.enjoyapier.cloud",
): string {
  return switchOrigin(input, legacyOrigin);
}

export function nextHref(
  input: string | URL,
  nextOrigin = import.meta.env.VITE_NEXT_ORIGIN ?? "https://oc-next.enjoyapier.cloud",
): string {
  return switchOrigin(input, nextOrigin);
}

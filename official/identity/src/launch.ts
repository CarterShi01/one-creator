/**
 * Opening an owned Instance from the official site.
 *
 * The official plane only decides *where* to send the browser. It always hands
 * over to the Instance's own browser login (`/v1/auth/start`), which in turn
 * asks the official site for a signed identity handoff. No Instance session is
 * created or forwarded here.
 */
export function cockpitStartUrl(cockpitLocation: string, officialOrigin: string): string {
  const destination = new URL(cockpitLocation, `${new URL(officialOrigin).origin}/`);
  const target = new URL("/v1/auth/start", destination.origin);
  target.searchParams.set("return_to", destination.pathname || "/");
  return target.toString();
}

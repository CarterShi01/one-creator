/** Official sign-in and sign-out. These are official-identity routes; no Instance is involved. */
export function officialLoginUrl(returnTo: string): string {
  return `/api/auth/start?return_to=${encodeURIComponent(returnTo)}`;
}

export const admissionApi = {
  login(returnTo: string): void {
    window.location.assign(officialLoginUrl(returnTo));
  },
  logout(): void {
    window.location.assign("/api/auth/logout");
  },
};

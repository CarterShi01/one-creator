/** Safe projections from the existing Account HTTP boundary; never credentials. */
export interface MyAccount {
  readonly ok: boolean;
  readonly account: {
    readonly id: string;
    readonly display_name?: string;
    readonly role: string;
    readonly status: string;
    readonly tenant_role?: string;
    readonly effective_permissions?: readonly string[];
  };
  readonly identity: { readonly email: string; readonly display_name: string } | null;
  readonly projects: readonly string[];
}

export interface AccountCredential {
  readonly label: string;
  readonly engine: string;
  readonly kind: string;
  readonly issued_at: string | null;
  readonly expires_at: string | null;
  readonly last_seen: string | null;
  readonly revoked: boolean;
  readonly machine_ref?: string | null;
  readonly oauth_client_id?: string | null;
}

/** How this OC is reached: `GET|POST /v1/system/address`. */

export interface InstanceCertificate {
  readonly not_after: string;
  readonly issuer: string;
  readonly valid: boolean;
}

export interface InstanceAddressChange {
  readonly public_host: string | null;
  readonly at: string;
  readonly applied: boolean;
  readonly origin?: string;
  readonly previous_origin?: string;
  readonly error?: string;
}

export interface InstanceAddress {
  readonly schema: "oc.instance-address/1";
  /** False when this OC is not run by the installed runtime (development). */
  readonly managed: boolean;
  readonly placement: "local" | "private-cloud" | null;
  readonly public_host: string | null;
  readonly address_kind: "ip" | "domain" | null;
  readonly origin: string | null;
  readonly workbench_origin: string | null;
  /** An address change that was accepted and is about to be applied. */
  readonly pending_host: string | null;
  readonly certificate: InstanceCertificate | null;
  readonly last_change: InstanceAddressChange | null;
  readonly can_change: boolean;
  readonly changed?: boolean;
}

export interface InstanceAddressRequest {
  readonly public_host: string;
  readonly acknowledge_mismatch?: boolean;
}

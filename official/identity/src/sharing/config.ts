export interface SharingBudgets {
  readonly totalBytes: number;
  readonly senderBytes: number;
  readonly senderItems: number;
}

export const DEFAULT_SHARING_BUDGETS: SharingBudgets = Object.freeze({
  totalBytes: 10 * 1024 ** 3,
  senderBytes: 512 * 1024 ** 2,
  senderItems: 1000,
});

export interface SharingConfig {
  readonly stateDir: string;
  readonly masterKeyBase64: string;
  readonly budgets: SharingBudgets;
}

function positiveInteger(value: string | undefined, fallback: number, name: string): number {
  if (value === undefined) return fallback;
  if (!/^[1-9][0-9]*$/.test(value) || !Number.isSafeInteger(Number(value)) || String(Number(value)) !== value) {
    throw new Error(`${name} must be a positive safe decimal integer`);
  }
  return Number(value);
}

export function sharingBudgets(env: Readonly<Record<string, string | undefined>>): SharingBudgets {
  return {
    totalBytes: positiveInteger(env.OC_SHARING_STORAGE_MAX_BYTES, DEFAULT_SHARING_BUDGETS.totalBytes, "OC_SHARING_STORAGE_MAX_BYTES"),
    senderBytes: positiveInteger(env.OC_SHARING_SENDER_MAX_BYTES, DEFAULT_SHARING_BUDGETS.senderBytes, "OC_SHARING_SENDER_MAX_BYTES"),
    senderItems: positiveInteger(env.OC_SHARING_SENDER_MAX_ITEMS, DEFAULT_SHARING_BUDGETS.senderItems, "OC_SHARING_SENDER_MAX_ITEMS"),
  };
}

export function sharingMasterKey(value: string): Buffer {
  const key = Buffer.from(value, "base64");
  if (!/^[A-Za-z0-9+/]{43}=$/.test(value) || key.length !== 32
      || key.toString("base64") !== value) {
    throw new Error("OC_SHARING_MASTER_KEY_B64 must be canonical base64 for exactly 32 bytes");
  }
  return key;
}

export function sharingConfig(
  env: Readonly<Record<string, string | undefined>>,
  homeEnabled: boolean,
): SharingConfig | null {
  if (env.OC_SHARING_ENABLED !== "1") return null;
  if (!homeEnabled) throw new Error("OC_SHARING_ENABLED=1 requires OC_HOME_ENABLED=1");
  if (!env.OC_SHARING_STATE_DIR?.trim()) {
    throw new Error("OC_SHARING_STATE_DIR is required when OC_SHARING_ENABLED=1");
  }
  sharingMasterKey(env.OC_SHARING_MASTER_KEY_B64 ?? "");
  return {
    stateDir: env.OC_SHARING_STATE_DIR,
    masterKeyBase64: env.OC_SHARING_MASTER_KEY_B64!,
    budgets: sharingBudgets(env),
  };
}

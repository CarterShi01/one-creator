import { createHmac, timingSafeEqual } from "node:crypto";

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .filter(([, item]) => item !== undefined)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

export function signInteraction(secret: Buffer, command: unknown, proposal: unknown): string {
  return createHmac("sha256", secret)
    .update(canonical({ command, proposal }), "utf8")
    .digest("hex");
}

export function verifyInteractionSignature(
  secret: Buffer,
  token: unknown,
  command: unknown,
  proposal: unknown,
): boolean {
  if (typeof token !== "string" || !/^[0-9a-f]{64}$/.test(token)) return false;
  const expected = signInteraction(secret, command, proposal);
  return timingSafeEqual(Buffer.from(token, "hex"), Buffer.from(expected, "hex"));
}

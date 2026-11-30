import { createHash, generateKeyPairSync, randomBytes, sign } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { publicKeyThumbprint } from "../dist/src/home/activation.js";
import { FileHomeRepository } from "../dist/src/home/file-store.js";
import { HomeService } from "../dist/src/home/service.js";
import { SharingInstanceAuthenticator, sharingRequestMessage } from "../dist/src/sharing/auth.js";
import { FileSharingRepository } from "../dist/src/sharing/file-store.js";
import { SharingService } from "../dist/src/sharing/service.js";
import { seedInstance } from "./fixtures.mjs";

export const validationRoot = fileURLToPath(new URL("../.validation-state/", import.meta.url));

export function sharingDirectory(prefix = "sharing-") {
  mkdirSync(validationRoot, { recursive: true, mode: 0o700 });
  return mkdtempSync(join(validationRoot, prefix));
}

export function keys() {
  const pair = generateKeyPairSync("ed25519");
  return {
    privateKey: pair.privateKey,
    publicKeyPem: pair.publicKey.export({ type: "spki", format: "pem" }).toString(),
  };
}

export function fixture() {
  const directory = sharingDirectory();
  const homeDirectory = join(directory, "home");
  const sharingStateDirectory = join(directory, "sharing");
  let now = Date.now();
  const clock = () => now;
  const homeRepository = new FileHomeRepository(homeDirectory);
  const home = new HomeService(homeRepository, clock);
  const accounts = ["sender", "recipient", "stranger"].map((name) => home.signIn({
    issuer: "https://identity.example.test/",
    subject: `sharing-${name}`,
    email: `${name}@example.test`,
    displayName: `Sharing ${name}`,
  }, 3600));
  const [sender, recipient, stranger] = accounts;
  const senderKeys = keys();
  const recipientKeys = keys();
  const instances = [
    ["sharing-sender-instance", sender, senderKeys],
    ["sharing-recipient-instance", recipient, recipientKeys],
  ];
  for (const [id, signedIn, pair] of instances) {
    seedInstance(homeRepository, signedIn.account.id, {
      id, name: id, placement: "existing_server",
      cockpitPath: "https://private.example.test/cockpit", version: "0.1.0",
      publicKeyPem: pair.publicKeyPem,
      publicKeyThumbprint: publicKeyThumbprint(pair.publicKeyPem),
    }, clock);
  }
  const masterKey = randomBytes(32).toString("base64");
  const repository = new FileSharingRepository(sharingStateDirectory, masterKey, { clock });
  const service = new SharingService(homeRepository, repository, clock);
  const authenticator = new SharingInstanceAuthenticator(homeRepository, repository, clock);
  const senderPrincipal = { account: sender.account, instanceId: instances[0][0] };
  const recipientPrincipal = { account: recipient.account, instanceId: instances[1][0] };
  const strangerPrincipal = { account: stranger.account, instanceId: null };
  return {
    directory, homeDirectory, sharingStateDirectory, homeRepository, home,
    sender, recipient, stranger, senderKeys, recipientKeys, masterKey,
    repository, service, authenticator, senderPrincipal, recipientPrincipal, strangerPrincipal, clock,
    advance(milliseconds) { now += milliseconds; },
    close() { rmSync(directory, { recursive: true, force: true }); },
  };
}

export function payload(context, overrides = {}) {
  const bytes = Buffer.from("opaque-resource-package: private bytes must never be plaintext on disk", "utf8");
  const digest = createHash("sha256").update(bytes).digest("hex");
  return {
    intent_id: "intent-test-001",
    draft_id: "draft-test-001",
    draft_revision: 3,
    recipients: [context.recipient.account.id],
    subject: "private subject marker for sharing at rest",
    body: "private body marker: only the authorized account sees this.",
    package_base64: bytes.toString("base64"),
    package_digest: digest,
    human_confirmation: {
      draft_revision: 3,
      package_digest: digest,
      confirmed_at: new Date(context.clock()).toISOString(),
    },
    ...overrides,
  };
}

export function signedHeaders(context, {
  method = "GET",
  path = "/api/sharing/status",
  body = Buffer.alloc(0),
  nonce = randomBytes(24).toString("base64url"),
  timestamp = String(Math.floor(context.clock() / 1000)),
  instanceId = context.senderPrincipal.instanceId,
  privateKey = context.senderKeys.privateKey,
} = {}) {
  return {
    "x-oc-instance-id": instanceId,
    "x-oc-timestamp": timestamp,
    "x-oc-nonce": nonce,
    "x-oc-signature": sign(
      null, sharingRequestMessage(method, path, timestamp, nonce, body), privateKey,
    ).toString("base64url"),
  };
}

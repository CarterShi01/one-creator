import { createPublicKey, randomBytes } from "node:crypto";
import { existsSync } from "node:fs";
import { createServer } from "node:http";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { publicKeyThumbprint } from "../../dist/src/home/activation.js";
import { FileHomeRepository } from "../../dist/src/home/file-store.js";
import { HomeService } from "../../dist/src/home/service.js";
import { SharingInstanceAuthenticator } from "../../dist/src/sharing/auth.js";
import { sharingMasterKey } from "../../dist/src/sharing/config.js";
import { FileSharingRepository } from "../../dist/src/sharing/file-store.js";
import { SharingHttp } from "../../dist/src/sharing/http.js";
import { SharingService } from "../../dist/src/sharing/service.js";
import { seedInstance } from "../fixtures.mjs";

function object(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function party(value, role) {
  if (!object(value) || typeof value.id !== "string" || !/^[A-Za-z0-9._~-]{1,128}$/.test(value.id)
      || typeof value.publicKeyPem !== "string") {
    throw new Error(`${role} requires id and an Ed25519 publicKeyPem`);
  }
  const key = createPublicKey(value.publicKeyPem);
  if (key.asymmetricKeyType !== "ed25519") throw new Error(`${role} publicKeyPem must be Ed25519`);
  return {
    id: value.id,
    publicKeyPem: key.export({ type: "spki", format: "pem" }).toString(),
    identity: {
      issuer: value.issuer ?? "https://identity.sharing-fixture.test",
      subject: value.subject ?? `sharing-python-${role}`,
      email: value.email ?? `${role}@sharing-fixture.test`,
      displayName: value.display_name ?? `Python sharing ${role}`,
    },
  };
}

function configuration() {
  if (process.argv.length !== 3) {
    throw new Error("Usage: node tests\\support\\sharing-python-center.mjs <fixture-json>");
  }
  const input = JSON.parse(process.argv[2]);
  if (!object(input) || typeof input.root !== "string" || !input.root.trim()) {
    throw new Error("fixture JSON requires a dedicated project-local root directory");
  }
  const root = resolve(input.root);
  const repositoryRoot = fileURLToPath(new URL("../../../../", import.meta.url));
  const rootRelative = relative(repositoryRoot, root);
  if (!rootRelative || rootRelative === ".." || rootRelative.startsWith(`..${sep}`) || isAbsolute(rootRelative)) {
    throw new Error("fixture root must be a dedicated descendant of the repository, not a system temporary directory");
  }
  const sender = party(input.sender, "sender");
  const recipient = party(input.recipient, "recipient");
  if (sender.id === recipient.id) throw new Error("sender and recipient require different Instance IDs");
  if (input.master_key_b64 === undefined && existsSync(join(root, "sharing", "sharing-state.enc"))) {
    throw new Error("restarting an existing fixture root requires the original master_key_b64");
  }
  const masterKey = input.master_key_b64 ?? randomBytes(32).toString("base64");
  if (typeof masterKey !== "string") throw new Error("master_key_b64 must be canonical base64 for 32 bytes");
  sharingMasterKey(masterKey);
  return { root, sender, recipient, masterKey };
}

function seedParty(repository, home, configured) {
  const signedIn = home.signIn(configured.identity, 3600);
  const thumbprint = publicKeyThumbprint(configured.publicKeyPem);
  const instance = repository.read().instances.find((candidate) => candidate.id === configured.id);
  if (instance) {
    if (instance.ownerAccountId !== signedIn.account.id || instance.publicKeyThumbprint !== thumbprint
        || instance.status !== "ready") {
      throw new Error("existing fixture Instance must retain its owner, public key and ready status");
    }
  } else {
    seedInstance(repository, signedIn.account.id, {
      id: configured.id, name: configured.id, placement: "existing_server",
      cockpitPath: "/cockpit", version: "python-sharing-fixture",
      publicKeyPem: configured.publicKeyPem, publicKeyThumbprint: thumbprint,
    });
  }
  const account = repository.read().accounts.find((candidate) => candidate.id === signedIn.account.id);
  return {
    account_id: account.id, instance_id: configured.id,
    issuer: account.issuer, subject: account.subject,
    email: account.email, display_name: account.displayName,
  };
}

function respond(res, status, error) {
  res.writeHead(status, { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" });
  res.end(JSON.stringify({ error }));
}

async function main() {
  const input = configuration();
  const homeRepository = new FileHomeRepository(join(input.root, "home"));
  const home = new HomeService(homeRepository);
  const sender = seedParty(homeRepository, home, input.sender);
  const recipient = seedParty(homeRepository, home, input.recipient);
  const sharingRepository = new FileSharingRepository(join(input.root, "sharing"), input.masterKey);
  const sharing = new SharingService(homeRepository, sharingRepository);
  const instances = new SharingInstanceAuthenticator(homeRepository, sharingRepository);
  const handle = async (req, res) => {
    const http = new SharingHttp(home, sharing, instances, origin);
    const url = new URL(req.url ?? "/", origin);
    if (!(await http.handle(req, res, url))) respond(res, 404, "not_found");
  };
  const server = createServer((req, res) => {
    handle(req, res).catch(() => {
      if (!res.headersSent) respond(res, 500, "internal");
      else res.end();
    });
  });
  await new Promise((resolveListening, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.off("error", reject);
      resolveListening();
    });
  });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const lifetime = new Promise((resolveClosed) => {
    let closing = false;
    function stop(error) {
      if (closing) return;
      closing = true;
      if (error instanceof Error) {
        process.stderr.write(`sharing-python-center: ${error.message}\n`);
        process.exitCode = 1;
      }
      process.stdin.destroy();
      server.close(resolveClosed);
      server.closeAllConnections();
    }
    server.once("error", stop);
    process.stdin.once("end", () => stop());
    process.stdin.once("close", () => stop());
    process.stdin.once("error", stop);
    process.once("SIGTERM", () => stop());
    process.once("SIGINT", () => stop());
    process.stdout.once("error", stop);
    process.stdin.resume();
  });
  process.stdout.write(`${JSON.stringify({ origin, sender, recipient })}\n`);
  await lifetime;
}

main().catch((error) => {
  process.stderr.write(`sharing-python-center: ${error.message}\n`);
  process.exitCode = 1;
});

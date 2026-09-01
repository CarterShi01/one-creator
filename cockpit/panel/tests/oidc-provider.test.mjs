import assert from "node:assert/strict";
import { createHash, createPublicKey, generateKeyPairSync, verify } from "node:crypto";
import { test } from "node:test";

import { OidcProvider } from "../dist/panel/src/oidc-provider.js";

function provider() {
  const { privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
  const pem = privateKey.export({ type: "pkcs8", format: "pem" });
  return new OidcProvider({
    issuer: "http://127.0.0.1:8787/api/oidc",
    clientId: "omnigent-cockpit",
    clientSecret: "s".repeat(48),
    redirectUri: "http://127.0.0.1:6767/auth/callback",
    signingPrivateKeyBase64: Buffer.from(pem).toString("base64"),
    identityDomain: "accounts.one-creator.local",
    cookieSecure: false,
  });
}

function authorization(verifier) {
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  return new URLSearchParams({
    response_type: "code",
    client_id: "omnigent-cockpit",
    redirect_uri: "http://127.0.0.1:6767/auth/callback",
    scope: "openid email profile",
    state: "state-1",
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
}

function codeFrom(location) {
  return new URL(location).searchParams.get("code") ?? "";
}

test("discovery and JWKS expose one RS256 first-party issuer", () => {
  const oidc = provider();
  assert.equal(oidc.discovery().body.issuer, oidc.issuer);
  const keys = oidc.jwks().body.keys;
  assert.equal(keys.length, 1);
  assert.equal(keys[0]?.alg, "RS256");
  assert.equal(keys[0]?.kty, "RSA");
});

test("authorization requires exact client, callback, state, and PKCE", () => {
  const oidc = provider();
  const request = authorization("v".repeat(43));
  request.set("redirect_uri", "https://attacker.example/callback");
  assert.equal(oidc.authorize(request, { id: "carter" }).status, 400);

  const oversized = authorization("v".repeat(43));
  oversized.set("state", "s".repeat(1025));
  assert.equal(oidc.authorize(oversized, null).status, 400);
});

test("logged-out authorization is held in an HttpOnly signed cookie", () => {
  const oidc = provider();
  const request = authorization("v".repeat(43));
  const held = oidc.authorize(request, null);
  assert.equal(held.status, 302);
  assert.equal(held.headers?.location, "/?oidc_resume=1");
  assert.match(held.headers?.["set-cookie"] ?? "", /HttpOnly; SameSite=Lax/);
  const cookie = (held.headers?.["set-cookie"] ?? "").split(";", 1)[0]?.split("=", 2)[1] ?? "";
  const resumed = oidc.resume(cookie, { id: "carter" });
  assert.equal(resumed.status, 302);
  assert.match(resumed.headers?.location ?? "", /\/api\/oidc\/authorize\?/);
  assert.equal(oidc.resume(`${cookie}x`, { id: "carter" }).status, 400);
});

test("authorization code is single-use, PKCE-bound, and yields a verifiable identity", () => {
  const oidc = provider();
  const verifier = "v".repeat(43);
  const authorize = oidc.authorize(authorization(verifier), { id: "carter" });
  const code = codeFrom(authorize.headers?.location ?? "");
  assert.ok(code);

  const token = oidc.token(new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: "http://127.0.0.1:6767/auth/callback",
    client_id: "omnigent-cockpit",
    client_secret: "s".repeat(48),
    code_verifier: verifier,
  }));
  assert.equal(token.status, 200);
  const idToken = token.body.id_token;
  const [header, payload, signature] = idToken.split(".");
  assert.ok(header && payload && signature);
  const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
  assert.equal(claims.sub, "urn:one-creator:account:carter");
  assert.equal(claims.email, "carter@accounts.one-creator.local");
  assert.equal(claims.aud, "omnigent-cockpit");
  const jwk = oidc.jwks().body.keys[0];
  assert.equal(verify(
    "RSA-SHA256",
    Buffer.from(`${header}.${payload}`, "ascii"),
    createPublicKey({ key: jwk, format: "jwk" }),
    Buffer.from(signature, "base64url"),
  ), true);

  assert.equal(oidc.token(new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: "http://127.0.0.1:6767/auth/callback",
    client_id: "omnigent-cockpit",
    client_secret: "s".repeat(48),
    code_verifier: verifier,
  })).status, 400);
});

test("a failed PKCE exchange also consumes the code", () => {
  const oidc = provider();
  const verifier = "v".repeat(43);
  const code = codeFrom(oidc.authorize(authorization(verifier), { id: "carter" }).headers?.location ?? "");
  const common = {
    grant_type: "authorization_code",
    code,
    redirect_uri: "http://127.0.0.1:6767/auth/callback",
    client_id: "omnigent-cockpit",
    client_secret: "s".repeat(48),
  };
  assert.equal(oidc.token(new URLSearchParams({ ...common, code_verifier: "x".repeat(43) })).status, 400);
  assert.equal(oidc.token(new URLSearchParams({ ...common, code_verifier: verifier })).status, 400);
});

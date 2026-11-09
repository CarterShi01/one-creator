import assert from "node:assert/strict";
import test from "node:test";

import {
  publicIdentityFailure,
  WorkosIdentityClient,
  safeReturnTo,
} from "../dist/src/identity-client.js";

const config = {
  clientId: "client_test",
  apiKey: "sk_test_secret",
  redirectUri: "https://oc.example/api/auth/callback",
  issuer: "https://api.workos.com/",
  authorizationEndpoint: "https://api.workos.com/user_management/authorize",
  authenticationEndpoint: "https://api.workos.com/user_management/authenticate",
  logoutEndpoint: "https://api.workos.com/user_management/sessions/logout",
  logoutReturnUri: "https://oc.example/",
};

test("return routes remain same-origin", () => {
  assert.equal(safeReturnTo("/link?request=ABCD"), "/link?request=ABCD");
  assert.equal(safeReturnTo("//attacker.example/path"), "/account");
  assert.equal(safeReturnTo("https://attacker.example/path"), "/account");
  assert.equal(safeReturnTo("/\\attacker.example/path"), "/account");
  assert.equal(safeReturnTo("/console#claim=ABCD-EFGH"), "/console#claim=ABCD-EFGH");
  assert.equal(safeReturnTo("/account#claim=ABCD-EFGH"), "/account#claim=ABCD-EFGH");
  assert.equal(safeReturnTo("/desktop-auth?request=abc"), "/desktop-auth?request=abc");
});

test("browser auth failures are bounded and do not reflect provider detail", () => {
  assert.equal(publicIdentityFailure(new Error("provider detail"), "access_denied"), "cancelled");
  assert.equal(publicIdentityFailure(new Error("invalid_identity_flow")), "sign_in_expired");
  assert.equal(publicIdentityFailure(new Error("secret provider response")), "sign_in_failed");
  assert.equal(publicIdentityFailure("arbitrary failure"), "sign_in_failed");
});

test("AuthKit uses state and S256 PKCE and returns only a verified identity", async () => {
  let request;
  const accessPayload = Buffer.from(JSON.stringify({ sid: "session_test_123" })).toString("base64url");
  const client = new WorkosIdentityClient(config, async (_input, init) => {
    request = JSON.parse(init.body);
    return new Response(JSON.stringify({
      user: {
        id: "user_test_123",
        email: "OWNER@EXAMPLE.COM",
        email_verified: true,
        first_name: "Owner",
        last_name: "Example",
      },
      access_token: `x.${accessPayload}.x`,
    }), { status: 200, headers: { "content-type": "application/json" } });
  }, () => 1_000_000);

  const authorization = new URL(client.begin("/link?request=ABCD"));
  assert.equal(authorization.searchParams.get("provider"), "authkit");
  assert.equal(authorization.searchParams.get("code_challenge_method"), "S256");
  assert.ok(authorization.searchParams.get("code_challenge"));
  const state = authorization.searchParams.get("state");
  const result = await client.complete("code_test", state, {
    ipAddress: "127.0.0.1", userAgent: "test",
  });
  assert.equal(request.grant_type, "authorization_code");
  assert.equal(request.client_secret, config.apiKey);
  assert.ok(request.code_verifier);
  assert.equal(result.returnTo, "/link?request=ABCD");
  assert.deepEqual(result.identity, {
    issuer: "https://api.workos.com",
    subject: "user_test_123",
    email: "owner@example.com",
    display_name: "Owner Example",
    sessionId: "session_test_123",
  });
  // The official plane never mints Instance assertions.
  assert.equal("assertion" in client, false);
  await assert.rejects(() => client.complete("code_test", state), /invalid_identity_flow/);
});

test("logout session hint is signed and tamper evident", () => {
  const client = new WorkosIdentityClient(config, fetch, () => 1_000_000);
  const cookie = client.identitySessionCookie("session_test_123", true, 60);
  const value = cookie.split(";", 1)[0].split("=", 2)[1];
  const logout = new URL(client.logoutUrl(value));
  assert.equal(logout.searchParams.get("session_id"), "session_test_123");
  assert.equal(logout.searchParams.get("return_to"), config.logoutReturnUri);
  assert.equal(client.logoutUrl(`${value}tampered`), null);
  const rotated = new WorkosIdentityClient({ ...config, apiKey: "sk_test_rotated" }, fetch, () => 1_000_000);
  assert.equal(rotated.logoutUrl(value), null);
});

import assert from "node:assert/strict";
import test from "node:test";
import { MutationObserver, QueryClient } from "@tanstack/react-query";
import { CockpitApiError, apiErrorKind } from "@frontend/frontend-core";
import { ApiClient } from "../../src/query/api-client.ts";
import { createSharingApi } from "../../src/query/sharing.api.ts";
import {
  authoritativeSharingRefusal, canRetryAcceptedTeamPreview, sharingCommittedFailure, sharingFailure, TEAM_PUBLICATION_PENDING,
} from "../../src/query/sharing-model.ts";
import { connectionState, updateConnectionState } from "../../src/query/connection-state.ts";
import { operationMutationOptions, operationVariables } from "../../src/query/operation-mutation.ts";

function http(status, payload) {
  let requests = 0, authenticationFailures = 0;
  updateConnectionState({ identityVerified: true, compatible: true, transitioning: false, network: "online" });
  const client = new ApiClient({
    fetch: async () => { requests++; return new Response(JSON.stringify(payload), { status, headers: { "content-type": "application/json" } }); },
    onAuthenticationFailure: () => { authenticationFailures++; },
  });
  return { api: createSharingApi(client), requests: () => requests, authenticationFailures: () => authenticationFailures };
}
const error = (body, status = 503) => new CockpitApiError(status, apiErrorKind(status), String(body.error), false, body);

test("HTTP postcommit metadata survives the shared client and never becomes a generic automatically retryable 503", async () => {
  for (const payload of [
    { error: "private_send_receipt_failed", committed: true, retry_safe: false, result: { kind: "share", share_id: "share-existing", intent_id: "intent-existing" } },
    { error: TEAM_PUBLICATION_PENDING, committed: true, retry_safe: true, result: { kind: "team", status: "accepted" } },
  ]) {
    const transport = http(503, payload);
    await assert.rejects(transport.api.sendDraft({ draft_id: "d", expected_revision: 3, confirmed_digest: "digest" }), (failure) => {
      assert.equal(failure.status, 503);
      assert.equal(failure.retryable, false);
      assert.deepEqual(failure.details, payload);
      assert.equal(sharingCommittedFailure(failure).committed, true);
      assert.doesNotMatch(sharingFailure(failure), /未发送|未导入/);
      return true;
    });
    assert.equal(transport.requests(), 1);
    assert.equal(transport.authenticationFailures(), 0);
  }
});

for (const status of [403, 404, 410]) test(`authoritative HTTP ${status} is preserved instead of an empty mailbox or a successful result`, async () => {
  const transport = http(status, { error: `authoritative_${status}` });
  await assert.rejects(transport.api.mailbox("inbox"), (failure) => {
    assert.equal(failure.status, status);
    assert.equal(failure.retryable, false);
    assert.equal(failure.message, `authoritative_${status}`);
    assert.equal(sharingCommittedFailure(failure), null);
    assert.equal(authoritativeSharingRefusal(failure), true);
    assert.match(sharingFailure(failure), new RegExp(`HTTP ${status}`));
    if (status === 410) assert.equal(failure.kind, "not-found");
    return true;
  });
  assert.equal(transport.requests(), 1);
  assert.equal(transport.authenticationFailures(), status === 403 ? 1 : 0);
});

test("explicit disabled status is normal online data, not a network failure", async () => {
  const payload = { enabled: false, can_send: false, reason: "official_sharing_disabled", account: null, instance_id: null,
    limits: { package_bytes: 8388608, body_bytes: 65536, recipients: 10 } };
  const transport = http(200, payload);
  assert.deepEqual(await transport.api.status(), payload);
  assert.equal(connectionState().network, "online");
  assert.equal(transport.requests(), 1);
});

test("only accepted Team publication may be explicitly retried, bound to the identical original preview and digest", () => {
  const preview = { id: "preview-original", digest: "digest-original" };
  const payload = { error: TEAM_PUBLICATION_PENDING, committed: true, retry_safe: true, result: { kind: "team", status: "accepted" } };
  const committed = sharingCommittedFailure(error(payload));
  assert.equal(canRetryAcceptedTeamPreview(committed, preview, preview), true);
  assert.equal(canRetryAcceptedTeamPreview(committed, preview, { ...preview, id: "replacement" }), false);
  assert.equal(canRetryAcceptedTeamPreview(committed, preview, { ...preview, digest: "replacement" }), false);
  for (const change of [{ retry_safe: false }, { error: "another_failure" }, { result: { kind: "project" } },
    { result: { kind: "share", share_id: "s", intent_id: "i" } }]) {
    assert.equal(canRetryAcceptedTeamPreview(sharingCommittedFailure(error({ ...payload, ...change })), preview, preview), false);
  }
  assert.equal(authoritativeSharingRefusal(error({ error: "expired" }, 410)), true);
  assert.match(sharingFailure(error({ ...payload, retry_safe: false })), /已经发生|已发生|已接受/);
});

test("a committed response with incomplete result metadata still reports changed state but never authorizes a retry", () => {
  const failure = error({ error: "receipt_failed", committed: true, retry_safe: true, result: "not-an-object" });
  const committed = sharingCommittedFailure(failure);
  assert.equal(committed.committed, true);
  assert.equal(committed.result, undefined);
  assert.equal(canRetryAcceptedTeamPreview(committed, { id: "p", digest: "d" }, { id: "p", digest: "d" }), false);
  assert.match(sharingFailure(failure), /更改已经发生/);
});

test("the generic operation banner also preserves committed facts without logging result payloads as an ordinary failed write", async () => {
  updateConnectionState({ identityVerified: true, compatible: true, transitioning: false, network: "online", actionError: null });
  const client = new QueryClient();
  const failure = error({ error: "receipt_failed", committed: true, retry_safe: false,
    result: { kind: "share", share_id: "private-share-id", intent_id: "private-intent-id" } });
  const observer = new MutationObserver(client, operationMutationOptions({ mutationFn: async () => { throw failure; }, retry: false }));
  try {
    await assert.rejects(observer.mutate(operationVariables(undefined)), (received) => received === failure);
    assert.match(connectionState().actionError, /更改已经发生/);
    assert.doesNotMatch(connectionState().actionError, /private-share-id|private-intent-id|未发送|未导入/);
  } finally { client.clear(); updateConnectionState({ actionError: null }); }
});

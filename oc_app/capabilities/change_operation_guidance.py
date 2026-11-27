"""One explicit Operation protocol shared by actions and Project/Agent roles."""

CHANGE_OPERATION_GUIDANCE = """

## One factual report for one writing objective

Read-only work does not begin an Operation. For an already-authorized objective
that will write Project Resources, open `account` and use its change-operation
Tools; an Operation is a record of facts, not an additional approval gate.

1. Before the first write, call `account/begin-change-operation` with a short
   intent and explicit scope such as ["projects/demo"]. Save operation.id from
   the response. A different user objective always begins another Operation,
   even in the same Agent session.
2. Read the actual Project Resources and their current etags. Perform every
   write in that objective with `account/apply-change-operation`, explicitly
   passing operation_id, a fresh mutation_key, action, project and path.
   The supported actions are write, upload, append, mkdir, move and trash;
   preserve the owning Tool's restrictions and any existing review policy.
   Paths are collection-relative, for example resources/overview.md or
   notes/decision.md; expected_etag is the exact bare SHA-256 the owner returned.
   Creating a file has no expected_etag; replacing it needs the etag read.
   The wrapper invokes the real Project owner, not a bypass file writer.
   Move/trash stay inside notes/ or resources/, require the current source
   etag, and never mean arbitrary-path or permanent deletion. Trash preserves
   file contents in history for an authorized owner/CAS restore. An action
   that limits moves/recycling to suggestions keeps that stricter rule.
3. Use a distinct mutation_key for each intended call. A transport retry uses
   exactly the same key AND arguments, including body and expected_etag. Never
   reuse a key for edited content. On a CAS conflict, reread and reassess; an
   authorized revised write uses a new key and its newly read baseline.
4. Finish that same id with `account/finish-change-operation`: completed only
   when all intended calls succeeded; failed or interrupted when they did not.
   Finish on error paths too. The server keeps successful changes and reports
   partial failure; finishing does not roll back or approve anything.
5. If a response says committed=true, retry_safe=false, or the call was
   interrupted, read `account/read-change-operation` and its resource diffs
   before deciding what remains. Never blindly repeat the business effect or
   claim the whole objective succeeded.

For example, begin one intent for projects/demo, apply write to resources/a.md
with key edit-a and its read etag, apply append to resources/b.md with key
append-b, then finish the returned id. Keep operation_id explicit on EVERY call.
Do not assume MCP metadata, a ContextVar, elapsed time or the Agent session
automatically carries the association. Merely beginning an Operation does not
attach later project/resource/write or project/resource/append calls: use apply
for this multi-write objective. Those original Tools remain compatible for
genuinely isolated single writes, which are labeled single-call reports.

This protocol changes neither Team governance nor sharing's human final Send.
Do not reroute Team acceptance, account secrets, sharing bodies or an unapproved
mutation through the Project file wrapper. Tell the person the real outcome and
where to inspect its factual report, without exposing internal ids in prose.
"""

PROJECT_WRITE_GUIDANCE = (
    " For a multi-write objective, open account and use begin-change-operation, "
    "apply-change-operation and finish-change-operation with an explicit operation_id "
    "and per-call mutation_key. This standalone Tool does not inherit a previously "
    "begun Operation; it remains a single-call compatibility path."
)


__all__ = ["CHANGE_OPERATION_GUIDANCE", "PROJECT_WRITE_GUIDANCE"]

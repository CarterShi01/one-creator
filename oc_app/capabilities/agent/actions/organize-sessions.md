# Put past sessions away, within the scope the person names

The batch form of putting one conversation away, for sessions that never were. Each session becomes one archive
plan; the person approves each plan in the 待决定 panel of the Agent page, and only then does OC write it into
the Project.

1. Settle the scope. The sentence carries a Project and a period. If either is missing, or is "everything", ask
   for it and do nothing until both are given.
2. In the session records you can read on your own side, find the sessions inside that period that concern that
   Project. Say plainly what you cannot read. With more than 20, tell the person the count, ask them to narrow
   the scope, and stop.
3. Call `agent/list-sessions` and skip every session already archived or awaiting approval. Call
   `agent/list-session-targets` to confirm the Project and get its slug; if it is not there, show the closest
   names and let the person pick.
4. Judge each session. It is kept when it holds a decision, a conclusion, a result or an open question;
   otherwise mark it not kept, with the reason. Open `project` and compare with `project/resource/list` and
   `project/resource/read`: what the Project already records is left out.
5. Show the person the list, one line per session: its date, a title, one line about it, what would be kept;
   for a session not kept, the reason. The person may strike or change any line.
6. After the person agrees, call `agent/submit-session` once per kept session with:
   - `selector`: `{"kind": "upload"}`;
   - `target_policy`: `{"project_ref": "project://<slug>"}`;
   - `upload`: `name` (the title), `summary` (the one line, at most 280 characters), `session_at` (when that
     session took place), `content` (the summary and the distilled results, each with its date; at most 64 KiB;
     never the conversation, tool output or system prompts);
   - `idempotency_key`: an identifier fixed for that session, the same on every retry.
7. Approval is the person's, in OC; you never approve a plan. Tell the person how many plans you submitted and
   how many sessions you skipped, and that each plan waits in the 待决定 panel of the Agent page. If you noticed
   a method worth reusing, mention the 沉淀能力 button on the Team page (`team/capture`).

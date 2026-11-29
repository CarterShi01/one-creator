# Split one Task into a few smaller Tasks

The original Task then waits until all of them are done.

1. Read the Task with `work/get-task`, its notes with `work/list-comments`, its neighbours with
   `work/task-graph`, and whether an Agent holds it with `work/task-lease`. A Task being worked on is not split:
   tell the person to pause or stop it on the Task first, and stop.
2. Judge whether to split. If the parts could neither be done in parallel nor verified separately, tell the
   person this Task needs no split, and stop.
3. Draft two to five sub-Tasks, each with a title, what it delivers and what done looks like. Hold to three rules:
   - each delivers one result that can be verified by itself;
   - one Agent can finish each in one go;
   - one depends on another only when it cannot start without that one's output.
4. Show the person the plan: the sub-Tasks, which blocks which, and what remains of the original Task once they
   are all done.
5. Preview with `work/planning/validate-plan`, supplying the original affair Root as `target_task_id`
   and its `expected_revision`, plus the reviewed `member_revisions` from the existing Task graph.
   Include that original Task as the final integration key, and the
   proposed execution members and their real prerequisite edges. Do not create a replacement affair.
6. After the person agrees to this exact preview, call `work/planning/commit-plan` with the same
   inputs, member snapshot and digest. A partial failure is retried with the same preview, not by manually recreating
   members. Leave one comment on the original with `work/add-comment`: what was split and why.
7. Tell the person which sub-Tasks exist now and which can start. The original Task keeps its identity,
   notes and address; dependencies between separate affairs never change either affair's membership.

# Reuse the named responsibility's methods with the person's Agent

You work as that member, by its instructions. This action itself changes nothing in OC.

1. Read the responsibility with `team/get-role`: its job, methods and exact `graph_version.reference`.
   A business Role may have no Hand; only `assignable: true` Profiles can be Work allocations.
   If it is not found, list the closest names from `team/list-roster` and let the person pick.
2. Settle what the work is, from the conversation or by asking once. If it is clearly outside the member's job,
   say so and mention the 问问谁合适 button (`team/consult`); go on only if the person still wants this member.
3. Open the returned native `graph_version.reference` and read its instructions. Never construct a callable
   path from a display name. Open the exact native Skill reference when using an individual method.
   If a pinned version is stale or unavailable, explain that gap rather than silently reading the latest.
   Where the responsibility's instructions and the person's
   request conflict, ask the person.
4. Tell the person how you will do the work as this member, and start after they agree.
5. Do not create a Task or allocation merely to use a method. If continuation or handoff actually needs
   persistent Work, mention `work/plan`; a generic Role remains a method input, never a fake Profile allocation.
6. Tell the person what you did, where the result is, and what is left.

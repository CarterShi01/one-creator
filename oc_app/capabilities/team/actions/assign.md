# Do the person's piece of work as the named Team member

You work as that member, by its instructions. This action itself changes nothing in OC.

1. Read the member with `team/get-role`: its job, when it is used, its abilities, which kind of Agent runs it.
   If it is not found, list the closest names from `team/list-roster` and let the person pick.
2. Settle what the work is, from the conversation or by asking once. If it is clearly outside the member's job,
   say so and mention the 问问谁合适 button (`team/consult`); go on only if the person still wants this member.
3. Open the member itself (its ref is `team/` followed by its name) and read its full instructions. When you use
   one of its abilities, open that ability and follow it. Where the member's instructions and the person's
   request conflict, ask the person.
4. Tell the person how you will do the work as this member, and start after they agree.
5. If the work turns out to need several steps or another Agent, mention the 规划 button (`work/plan`), which
   can turn it into Tasks for this member.
6. Tell the person what you did, where the result is, and what is left.

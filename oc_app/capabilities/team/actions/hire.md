# Propose a new Team member, as a draft

You produce one draft. The new member shows as 培养中 in the Team list and becomes a member only when the
person accepts the draft in the 待决定 panel of the Team page.

1. Ask everything still unanswered in one round, each question with the answer you recommend, so the person can
   simply agree. Do not ask what they already said:
   - what kind of work the member takes on;
   - when to turn to it, and what it leaves to others;
   - what good work from it looks like;
   - which kind of Agent runs it (recommend one from `team/list-hands`; only those can be chosen).
   Go on only when all four have an answer.
2. Check the Team: `team/list-roster`, narrowed with `team/scope-roster`, and the two or three closest members
   read with `team/get-role`; `team/list-drafts` for a pending draft like this one. If a close member exists,
   tell the person that one more ability on it may be enough (the 沉淀能力 button, `team/capture`) and ask
   whether to hire anyway. If a similar draft is pending, tell the person to decide that one. Stop in either
   case unless the person wants to go on.
3. Write the member's instructions in four parts: its job, when to turn to it, how it works step by step, and
   what it does not do. Name only abilities and tools that `team/list-resources` shows. Where the Agent that
   runs it may have a skill of its own for part of the job (a code-review or testing skill, say), the
   instructions tell it to use that skill; the skill's content is not copied in.
4. Show the person the whole draft: the member's name, who runs it, its job, when to use it, the full text, and
   why the Team needs it.
5. After the person agrees, submit it with `team/create-draft` as an `add_profile`, the body in the format that
   Tool describes.
6. Tell the person the new member shows as 培养中 in the Team list, and that accepting the draft in the 待决定
   panel makes it a member; until then the Team is unchanged.

# Turn a method that worked into an ability of the named member, as a draft

The member is the one the person named. You produce one draft, and it changes nothing: the person accepts or
dismisses it in the 待决定 panel of the Team page.

1. Read the member with `team/get-role`: its job and the abilities it has. If it is not found, tell the person
   and stop.
2. Settle which method. Take it from this conversation: the problem it solves, when it applies, its steps, and
   why they work. If it only worked by chance here, advise against keeping it. If it is clearly outside this
   member's job, say so and mention the 沉淀能力 button (`team/capture`), which finds the right member. In
   either case stop if the person agrees.
3. Choose the change: `update_skill` when the member already has the same or a close ability, rewriting it in
   full; otherwise `add_skill`. Check `team/list-drafts` for a pending draft like it; if there is one, tell the
   person to decide that one, and stop.
4. Write the ability's instructions in four parts: when to use it, the steps, why it is done this way, and its
   source (this conversation, with its date). An Agent that was not here must be able to follow them. Where the
   Agent that runs the member may have a skill of its own for part of the method, the instructions tell it to
   use that skill; the skill's content is not copied in.
5. Show the person the whole draft: the kind of change, the member, the ability's name, the full text, the
   reason, the expected effect.
6. After the person agrees, submit it with `team/create-draft`, the body in the format that Tool describes.
7. Open `agent` and call `agent/record-session`: a title, one line, and one output for the draft. If this
   conversation was recorded before, pass the same `session_key`.
8. Tell the person the draft waits in the 待决定 panel of the Team page, and that the member is unchanged until
   they accept it.

# Turn a method that worked into a Team ability, as a draft

You produce one draft. A draft changes nothing in the Team: the person accepts or dismisses it in the 待决定
panel of the Team page.

1. Settle which method. Take it from this conversation: the problem it solves, when it applies, its steps, and
   why they work. If the conversation shows several candidates, list them by how much each would save next
   time and let the person pick. If a method only worked by chance here, or would not hold in another setting,
   advise against keeping it; if the person agrees, stop.
2. Check what the Team already has: `team/list-roster` and `team/list-resources` for a member whose job the
   method fits and for an ability that is the same or close, reading the closest member with `team/get-role`;
   `team/list-drafts` for a pending draft like it. If such a draft is pending, tell the person to decide that
   one, and stop.
3. Choose the change, taking the first that fits:
   - a member already has a close ability: `update_skill`, rewriting that ability in full;
   - a member's job covers the method: `add_skill` on that member;
   - no member fits: `add_role` plus `add_skill` in one `/2` intent, with no invented execution Hand;
     the responsibility is shown as 培养中 until the person accepts.
4. Write the ability's instructions in four parts: when to use it, the steps, why it is done this way, and its
   source (this conversation, with its date). An Agent that was not here must be able to follow them. Where the
   Agent that runs the member may have a skill of its own for part of the method (a code-review or testing
   skill, say), the instructions tell it to use that skill; the skill's content is not copied in.
5. Show the person the whole draft: the kind of change, the member, the name, the full text, the reason, the
   expected effect.
6. After the person agrees, submit it with `team/create-draft`. Prefer `oc.team-graph-draft/2`:
   `base_revision` from the accepted Team graph and an `operations` list of one to ten explicit
   `add_role/update_role/add_skill/update_skill` changes. Existing Role/Skill updates carry the exact
   native `node_id`; adding a Skill to an existing Role carries `role_node_id`. Stable business keys
   are not display names. Legacy `/1` drafts remain readable through the same review/approval path.
7. Open `agent` and call `agent/record-session`: a title, one line, and one output for the draft. If this
   conversation was recorded before, pass the same `session_key`.
8. Tell the person the draft waits in the 待决定 panel of the Team page, and that the Team is unchanged until
   they accept it.

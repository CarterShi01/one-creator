# Tidy the Team: clear members, no overlap

Every change is a draft the person accepts in the 待决定 panel of the Team page. Removing a member or an ability
is only ever a suggestion.

1. Read the Team: all members with `team/list-roster`, the ones that need a closer look with `team/get-role`,
   abilities and tools with `team/list-resources`, and drafts still waiting with `team/list-drafts`.
2. Put every member and ability in exactly one class:
   - fine;
   - overlapping: two members with the same job, or one ability written differently under several members;
   - unclear: the instructions do not say what it is responsible for or when to turn to it;
   - stale: an ability whose instructions are out of date or no longer match the member's job;
   - unused: nothing uses it, or it points at something that does not exist.
3. If the person narrowed the tidy to one focus — only overlapping members and abilities, or only stale and
   unused abilities — still classify everything, but plan changes for that focus only and say in one line how
   many items of the other classes you saw.
4. Show the person a plan, one line per member or ability that is not fine: which one, its class, the evidence,
   the change with its full new text. Change only what needs changing. Unused ones are listed as removal
   suggestions; what you cannot judge is listed for the person to decide; changes a waiting draft already
   covers are left out. If everything is fine, say so and stop.
5. After the person agrees, submit one draft per change with `team/create-draft`, the body in the format that
   Tool describes: `update_profile` for a member's instructions, `update_skill` for an ability.
6. Tell the person how many drafts wait in the 待决定 panel of the Team page, and list the removals you
   suggest they consider themselves.

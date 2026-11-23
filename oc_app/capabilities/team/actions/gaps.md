# Find the members and abilities the Team lacks

Read only. You submit no draft.

1. Read the Team: all members with `team/list-roster`, its abilities with `team/list-resources`, the kinds of
   Agent that can run members with `team/list-hands`; look closer at a member with `team/get-role`.
2. Read what the person actually works on: open `project` and list the Projects with `project/list-projects`;
   open `work` and list the Tasks with `work/list-tasks`, noting Tasks with no member and Tasks that name a
   missing capability. If the person named a scope, look only there.
3. Compare the two and look for:
   - work that comes up again and again with no member responsible for it;
   - a member responsible for work but lacking an ability it needs;
   - work only one kind of Agent can run, with no one to do it otherwise.
   Every finding names the Project or Task it comes from; drop any that cannot.
4. Tell the person what is missing, on what evidence, and which gap to close first. If there is no clear gap,
   say so.
5. To close a gap, mention the 招新成员 button for a missing member (`team/hire`) and the 沉淀能力 button for a
   missing ability (`team/capture`).

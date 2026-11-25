# Pick up where the last session left off

Read only.

1. Read your own session records with `agent/list-sessions`, newest first. If the person named a Project or a
   session, take that one; otherwise take the latest, and tell the person which one you took. If there is no
   record, say so, mention the 归档当前对话 button (`agent/archive-session`) for the end of a conversation, and stop.
2. Read what that session left: its one line and its outputs. Follow every output to where it is now:
   - a page: open `project` and read it with `project/resource/read`;
   - a Task: open `work` and read it with `work/get-task`;
   - a Team draft: note that it exists; the person decides it on the Team page.
   A session still awaiting approval has written nothing yet: go by its one line and remind the person to approve it.
   Then read how things stand today: the Project with `project/get-project`, and its unfinished Tasks with
   `work/list-tasks`.
3. Tell the person in a few sentences: where the last session stopped, what was decided, what is left, and
   where you would continue. Start only after they confirm the direction. Where the record and the person
   disagree, say what the record holds and follow the person.

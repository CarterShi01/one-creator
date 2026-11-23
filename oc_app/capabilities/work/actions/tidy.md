# Make the Task list match reality

1. Read Tasks and dependencies with `work/list-tasks` and `work/task-graph`; look closer with `work/get-task`
   where unsure, and check with `work/task-lease` whether an Agent holds a Task. If the person named a Project,
   look only at that Project.
2. Put every Task in exactly one class; each class has one handling:
   - fine: leave it;
   - held by an Agent: leave it, and only tell the person;
   - finished but not marked: move it to done;
   - purpose no longer holds: archive it;
   - duplicate of another Task: keep the clearer one and archive the other;
   - a dependency that no longer holds: remove that dependency;
   - title or description does not say what to do: rewrite it.
   Every judgement needs evidence (which entry of the Task's record, or which Task already covers it); without
   evidence, list the Task for the person to decide.
3. Show the person a list, one line per Task to change: its class, the evidence, the handling; for a rewrite,
   the full new text. If every Task is fine, say so and stop.
4. After the person agrees, carry out each line: `work/move-task` for status, `work/update-task` for content,
   `work/remove-dependency`, `work/archive-task`; with every status change or archive, leave the reason with
   `work/add-comment`. An automatic Task becomes done only when the Agent that claimed it submits it; you
   cannot move it and OC refuses, so list such Tasks for the person.
5. Tell the person how many Tasks you handled and which are left for them to decide.

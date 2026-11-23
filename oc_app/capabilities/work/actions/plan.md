# Plan one thing as a few Tasks

A Task is work left for later, picked up by you or another Agent. What can be finished in this conversation
gets no Task.

1. Settle what is to be achieved. Start from what this conversation already said. Ask what is still missing in
   one round, each question with the answer you recommend, so the person can simply agree:
   - what done looks like, as a result the person can see;
   - any deadline, and anything that must not be touched;
   - which Project it belongs to (open `project`, look up candidates with `project/list-projects` and
     recommend one; belonging to none is allowed).
   Look up every fact yourself and leave only decisions to the person. If the thing can be finished in this
   conversation, tell the person no Task is needed, and stop.
2. Open `work/planning/plan-work` and follow it through reading context, slicing and critique, until
   `work/planning/validate-plan` returns a preview. While slicing, hold to four rules:
   - vertical: each Task delivers one result that can be verified by itself; never slice by phase, such as all
     the research first and all the writing after;
   - one sitting: one Agent can finish a Task in one go; if not, slice again;
   - real blockers only: a Task depends on another only when it cannot start without that Task's output;
   - as few as possible: two Tasks that the same doer would always do back to back are one Task.
3. Tell the person the preview, one line per Task: its title, what it delivers, what done looks like, which Task
   blocks it, who would do it. Point out any Task no Team member suits, and say which Tasks can start now. Then
   ask three things: is the grain right, are the blockers right, should anything be merged or sliced further?
4. If the person wants changes, change and preview again. Once they explicitly agree to one preview, commit
   exactly that preview with `work/planning/commit-plan`. If the commit fails midway, commit the same preview
   again: Tasks already created are not duplicated.
5. Open `agent` and call `agent/record-session`: a title, one line, and one output per Task you just created.
   If this conversation was recorded before, pass the same `session_key`.
6. Tell the person which Tasks exist now and which can start; they are on OC's Work page.

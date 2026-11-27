# Claim the named Task and do it

The Task to claim is the one the person named.

1. Read the Task with `work/get-task`: what it is to deliver, what done looks like, its Project. Check with
   `work/task-lease` whether another Agent holds it. If one does, or the Task still waits for unfinished Tasks,
   tell the person how things stand, and stop.
2. Read its Task Context using `work/task-context/list-context` and `work/task-context/read-context`.
   If its execution contract is missing, settle the observable acceptance with
   the person and use `work/prepare-task` at the Task's current revision. Read selected inputs with
   `work/read-inputs`; a required source that changed or became unavailable must be resolved before
   execution. If you have not registered, call `work/claim/register-agent` with your Agent kind and machine.
3. Tell the person how you intend to do it. After they agree, claim it with `work/claim/claim-task`. If OC does
   not give it to you, tell the person the reason OC gave, and stop.
4. Work as the instructions returned with the Task say: inside the execution Role they name, reporting one
   sentence with `work/claim/report-progress` at the interval they state, and obeying the instruction in every
   answer (continue, pause, wait, stop). When a decision is the person's, ask with `work/claim/ask-human` and
   wait. The lease token goes into tool calls and nowhere else.
5. Once the results and acceptance evidence are published as instructed, show the person first, then finish
   with `work/claim/submit-task`. If you cannot go on, give the Task back with `work/claim/release-task`, saying
   where it is stuck.
6. Tell the person where the result is and what is left.

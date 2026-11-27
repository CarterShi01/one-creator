# Claim a Task from OC and do it

By saying the sentence the person agreed that you claim one. Before you start on it, they must know what you got.

1. If you have not registered with OC yet, call `work/claim/register-agent` with your kind of Agent and your machine.
2. Claim the next Task with `work/claim/next-task`; if the person named a Project, claim only inside it.
3. If nothing is offered, tell the person the reason OC gave and when to ask again, then list the Tasks that can
   start now with `work/ready-tasks`. If the person picks one, read `work/get-task` and its contract with
   `work/task-context/list-context` and `work/task-context/read-context`. If missing, agree observable
   acceptance and call `work/prepare-task` at its revision. Check selected sources with `work/read-inputs`,
   then claim it with `work/claim/claim-task`. If there is none to claim, stop.
4. Read the claimed Task with `work/get-task` and tell the person: which Task, what it is to deliver, what done
   looks like, how you intend to do it. Start when they agree. If they do not want you on it, give it back with
   `work/claim/release-task` and the reason.
5. Work as the instructions returned with the Task say: inside the execution Role they name, reporting one
   sentence with `work/claim/report-progress` at the interval they state, and obeying the instruction in every
   answer (continue, pause, wait, stop). When a decision is the person's, ask with `work/claim/ask-human` and
   wait. The lease token goes into tool calls and nowhere else.
6. Once the results and acceptance evidence are published as instructed, show the person first, then finish
   with `work/claim/submit-task`. If you cannot go on, give the Task back with `work/claim/release-task`, saying
   where it is stuck.
7. Tell the person which Task you did, where its result is, and what is left.

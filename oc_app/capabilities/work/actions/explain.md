# Explain one Task's outcome to the person

Read only. Say only what the record holds; where the record is silent, say the record does not have it. Raw
logs and credentials are not read out.

1. Read the record:
   - `work/get-task`: the Task and its acceptance criteria;
   - `work/task-lease`: who did it, how many attempts, the progress timeline;
   - `work/list-comments`: comments and added notes;
   - `work/task-graph`: when it has neighbours, its place in the whole piece of work;
   - `work/task-context/list-context` and `work/task-context/read-context` (`subject_ref` is
     `work://task/<task id>`): the result files, `findings.md` for conclusions and `acceptance.md` for the
     acceptance evidence.
2. Tell the person four things in everyday words: what the Task set out to deliver; what it delivered; why
   that counts as done, criterion by criterion; what is unfinished or worth watching. If the Task is not
   finished, tell them instead how far it got, where it is stuck and whom it waits for.

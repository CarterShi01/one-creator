# Review all Projects and suggest what to continue, pause, split, merge or redescribe

Read only. You suggest; you change no Project and create no Task.

1. Read the tree with `project/list-projects`: parents, tags, status, one-line descriptions. If the person named
   a Project or a tag (for example `area` or `goal`), look only at that part. A tag is a label; hierarchy is the
   parent Project.
2. For every Project in scope, read its description and status with `project/get-project`; then open `work` and
   read the status of its Tasks with `work/list-tasks`. Read status only: the number of Tasks says nothing
   about effort or progress, and having no Tasks is not a problem by itself.
3. Look for problems of three kinds, and fold signs that share one cause into one finding:
   - structure: an isolated Project, a wrong parent, several Projects doing the same thing;
   - description: it does not say what is to be achieved, or what counts as achieved;
   - work: an active Project with no Task heading its way, or a blocked Task waiting for the person.
4. Give the person the suggestions, each with four parts: the Project, the suggestion (continue, pause, split,
   merge, redescribe), the evidence, and what is still unknown. What you cannot judge is listed for the person
   to decide. Projects with no finding share one line.
5. When the person takes up a suggestion, tell them where it is done: descriptions and parents with the 整理全部
   button (`project/organize-all`), pausing and archiving on the Project page, Tasks with the 拆成任务 button
   (`project/plan`).

# Keep the useful results of one piece of work

1. Read the named Task with `work/get-task`. Read its existing results and acceptance through
   `work/task-context/list-context` and `work/task-context/read-context`. For a whole affair, use
   `work/task-graph` to identify its actual execution members. External prerequisites are evidence,
   not members. Do not treat unfinished or merely claimed work as accepted results.
2. Show what is worth keeping in three columns: project facts and materials, reusable methods, and
   later work. Leave a column empty when there is nothing useful; never manufacture content.
   Preserve the Task reference and exact source versions in each proposed item.
3. Use the existing owner procedures, opening them explicitly as needed: `project/save` for project
   materials, `team/capture` for a method draft, and `work/plan` for later work. For a curated project
   conclusion, open `project/resource` to propose it with the original Work result as evidence.
   A Task with no Project does not need to be moved or duplicated to retain its results.
4. Present each destination, the complete proposed text, what changes, and what remains a draft.
   Get agreement before writing. A Team draft still requires its precise Review decision; saving a
   result does not approve it. Do not send a share or change the original Task's completion state.
5. After writes, open `agent` and record one summary with the actual page, draft and Task references
   through `agent/record-session`, reusing the conversation's session key if already recorded.
   Show each item's actual owner receipt. Retry only missing items after reading existing targets;
   never report a partially completed three-column operation as all accepted.

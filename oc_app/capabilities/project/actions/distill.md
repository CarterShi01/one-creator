# Draw reusable lessons from one Project

A lesson is something to follow the next time the same situation comes up: a way of doing it, a criterion, a
trap, a checklist. A summary that retells the material is not a lesson.

1. Read the primary record: the Project's pages with `project/resource/list` and `project/resource/read`; then
   open `work`, list this Project's finished Tasks with `work/list-tasks`, and read the ones whose results
   matter with `work/get-task`.
2. Look for candidates of four kinds:
   - recurring: the same problem was solved more than once;
   - costly: a detour, or a decision that later proved wrong;
   - clearly easier: a way of working that turned out faster or steadier than the earlier one;
   - criterion: what a choice was actually based on.
   Every candidate needs a source (which page, which Task); drop any without one. If none is left, tell the
   person this Project yielded no reusable lesson, and stop.
3. Write each lesson in four lines: when it applies, what to do, why, source. If it holds only inside this
   Project, the first line says so.
4. Show them to the person ordered by how much effort each saves next time, and say where they will go: the
   Project's existing lessons page if there is one, otherwise a new lessons page under `notes/`.
5. Write the ones the person picks: `project/resource/append` to add, `project/resource/write` for a new page.
6. Tell the person how many were written and on which page. Point out each lesson that would hold in other
   Projects too: the 沉淀能力 button on the Team page (`team/capture`) turns it into a Team ability.

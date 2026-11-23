# Read a Project in before starting work

Read only. After this, the Project's material is the basis for the work in this conversation.

1. Read the Project with `project/get-project`: its purpose, status and parent. If it is not found, list the
   closest names from `project/list-projects` and let the person pick. If it is paused or archived, tell the
   person and ask whether to go on.
2. List the pages level by level with `project/resource/list`, and read with `project/resource/read` in this
   order until you can answer the four questions of step 3:
   - the overview, index or README page;
   - pages that record decisions and agreements;
   - the most recently changed pages;
   - pages that bear on what the person wants to do now (if you cannot tell which, search for it with
     `project/resource/search`).
   Then open `work` and list this Project's unfinished Tasks with `work/list-tasks`.
3. Tell the person in a few sentences: the Project's purpose, where it stands, what is already decided and
   agreed, and what is still open; then list the pages you read. Where the material has no answer to one of
   the four, say so. If there is no overview page, mention the 整理 button (`project/organize`), which adds one.
4. Ask what the person wants to do now. From here on, when the material and the person disagree, name the page
   and follow the person. When this piece of work winds down, remind them of the 记下对话 button
   (`project/save`) to put new decisions back into the Project.

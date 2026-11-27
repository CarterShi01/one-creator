# Read a Project in before starting work

Read only. After this, the Project's material is the basis for the work in this conversation.

1. Read the Project with `project/get-project`: its purpose, status and parent. If it is not found, list the
   closest names from `project/list-projects` and let the person pick. If it is paused or archived, tell the
   person and ask whether to go on.
2. Discover candidates first with `project/resource/context-candidates` (or one directory listing if that
   tool is unavailable). Without a question, return the topic identity and candidate paths; do not walk
   and read the whole content tree. When the current intent is known, select only relevant references,
   using existing search when useful. Read selected versions with `project/resource/read-version`,
   retain their actual etags and respect byte budgets. A missing historical version is a gap, never
   permission to substitute the current body.
   Folder names, doc_type and tags are classification, not knowledge authority; curation applies only
   to the exact body etag of its receipt. Parent Projects supply structure, not inherited permission or
   automatically inherited bodies. Open `work` only if unfinished work matters to this request.
3. Tell the person in a few sentences: the Project's purpose, where it stands, what is already decided and
   agreed, and what is still open; then list the pages you read. Where the material has no answer to one of
   the four, say so. If there is no overview page, mention the 整理 button (`project/organize`), which adds one.
4. Ask what the person wants to do now. From here on, when the material and the person disagree, name the page
   and follow the person. When this piece of work winds down, remind them of the 记下对话 button
   (`project/save`) to put new decisions back into the Project.

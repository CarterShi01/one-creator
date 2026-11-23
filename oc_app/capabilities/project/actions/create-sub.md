# Create a Project under the named Project

The parent is the Project the person named.

1. Read the parent with `project/get-project`. If it is not found, list the closest names from
   `project/list-projects` and let the person pick. If it is archived, tell the person nothing can be created
   under it, and stop.
2. Look at its existing children in `project/list-projects`. If one has a similar name or purpose, tell the
   person and ask whether to use that one; if yes, stop.
3. Ask everything still unanswered in one round, each question with the answer you recommend, so the person can
   simply agree. Do not ask what they already said:
   - what the sub-Project is to achieve, in one sentence;
   - its name;
   - how it relates to the parent: a phase of it, a part of it, or a branch.
   Go on only when all three have an answer.
4. Show the person the name and the one-sentence description. You choose the slug from the name (lowercase
   letters, digits, hyphens). Set a type only if the person asked for one, after `project/types/resolve`
   confirms the type exists.
5. After the person agrees, call `project/create-project` with `parent` set to the parent's slug.
6. Tell the person the sub-Project exists and which Project it is under. If this conversation already holds
   material for it, mention the 记下对话 button on it (`project/save`).

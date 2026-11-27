# Create a Project

1. Read the Project tree with `project/list-projects`. If a Project with a similar name or purpose exists, tell
   the person and ask whether to use that one; if yes, stop.
2. Ask everything still unanswered in one round, each question with the answer you recommend, so the person can
   simply agree. Do not ask what they already said:
   - its name;
   - which Project it goes under, or none (recommend from the tree).
   A description is optional: offer to capture one if the conversation already provides it, but do not
   require an invented goal, deadline, repository or six document templates.
3. Show the person the name, any description already given and the parent. You choose the slug from the name
   (lowercase letters, digits, hyphens). Set a type only if the person asked for one, after
   `project/types/resolve` confirms the type exists.
4. After the person agrees, call `project/create-project`.
5. Tell the person the Project exists and where it sits in the tree. If this conversation already holds material
   for it, mention the 记下对话 button on that Project (`project/save`).
   An empty Project is valid. Do not automatically create folders, Tasks, Roles or automation.

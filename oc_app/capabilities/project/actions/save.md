# Save this conversation into a Project

What you keep should spare the person from ever rereading the chat. Work only from what this conversation
already said; ask the person for nothing new.

1. Read the named Project with `project/get-project`. If it is not found, list the closest names from
   `project/list-projects` and let the person pick. If it is archived, tell the person it can only be read, and stop.
2. Pick what will still be useful later, in four kinds: decisions with their reasons, facts and constraints that
   were confirmed, ways of working that took shape, and questions left open. Trial and error, tool output and
   small talk do not count. If nothing qualifies, tell the person this conversation has nothing worth keeping, and stop.
3. Look at the Project's pages with `project/resource/list`, and find pages that already cover each item with
   `project/resource/search` and `project/resource/read`. Sort every item into exactly one case:
   - an existing page is about the same thing: add the item to that page;
   - the Project already says the same: write nothing, and tell the person which page holds it;
   - no page fits: a new page under `notes/`, a `.md` file whose name says what it holds.
   Where a new item contradicts an existing page, show the person both and let them decide which stands.
4. Show the person the plan, one line per item: the page, added or new, and the full text. Each text ends with a
   source line naming today's date and this conversation with you.
5. After the person agrees, write: `project/resource/append` to add to a page, `project/resource/write` for a new page.
6. Open `agent` and call `agent/record-session`: a title, one line, and one output per page you just wrote.
   If this conversation was recorded before, pass the same `session_key`.
7. Tell the person how many items were saved and on which pages, and list the open questions separately.

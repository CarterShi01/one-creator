# Put this conversation away: sort what it produced into Project, Team and Work

One entry for the whole conversation. You sort what it produced into three columns, the person agrees here in
the conversation, and each column lands where it belongs. OC keeps a summary and what was distilled, never the
conversation itself.

1. Go through this conversation only, and sort what is worth keeping into three columns, each item in one column:
   - project material: decisions with their reasons, confirmed facts and constraints, results produced, questions left open;
   - reusable methods: a way of doing something that worked here and would work again elsewhere;
   - things to do: work that was agreed or left unfinished and will not be done in this conversation.
   Trial and error, tool output, system prompts and small talk belong in no column. If all three are empty, tell
   the person this conversation has nothing worth keeping, and stop.
2. Find where the project material goes, looking it up yourself:
   - the Project: the one the person named; otherwise pick from `agent/list-session-targets`, and when several
     fit, show the closest and let the person choose;
   - the pages: open `project`, and with `project/resource/list`, `project/resource/search` and
     `project/resource/read` sort every item into one case: add to an existing page about the same thing; drop
     it because the Project already says the same; or a new `.md` page under `notes/`.
3. Show the person the plan, column by column. A column with nothing says so.
   - project material: one line per item with the page, added or new, and the full text, each text ending with
     a source line naming today's date and this conversation with you;
   - reusable methods: one line per method with what it is for and when it applies;
   - things to do: one line per thing with what done looks like.
   Add the session's title (a few words) and its one line (what was done and what is left, at most 280
   characters). The person may strike or change any line.
4. After the person agrees, write column by column, only the lines they kept:
   - project material: `project/resource/append` to add to a page, `project/resource/write` for a new page;
   - reusable methods: for each one open `team/capture` and follow it from its check of the Team onward, without
     its session-record step. It shows the person a full draft and submits it; a method becomes a Team ability
     only when the person accepts that draft on the Team page;
   - things to do: open `work/plan` and follow it from its slicing step to its commit, without its session-record
     step. Its preview is what the person agrees to for this column.
5. Call `agent/record-session` once: the title, the one line, the Project, and one output per page written, per
   draft submitted and per Task created. If this conversation was recorded before, pass the same `session_key`.
6. Tell the person, column by column, what landed where: which pages, which drafts waiting in the 待决定 panel
   of the Team page, which Tasks on the Work page. What they struck was not kept.

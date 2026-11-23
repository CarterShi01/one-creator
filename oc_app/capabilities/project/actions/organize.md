# Tidy one Project's pages

Change only the pages that need it; never rewrite for neatness. Moving and recycling pages is done by the
person on the Project page, so here you only suggest it.

1. Read the Project with `project/get-project` and list its pages level by level with `project/resource/list`.
   With more than 50 pages, tell the person the count and ask which folder to start with. Then read the pages you
   cannot place with `project/resource/read`, until every page is in exactly one class:
   - fine;
   - stale: a later decision overturned it and the page does not say so;
   - duplicate: another page covers the same thing;
   - hard to find: wrong place, or a name that does not say what it holds.
   Also check for an overview page: one that tells a newcomer, human or Agent, what the Project is, where it
   stands and which page holds what.
2. Show the person a plan, one line per page that is not fine: the page, its class, the evidence, the handling.
   What you cannot judge is listed for the person to decide. If every page is fine, say so and stop. Handling:
   - stale: add an entry to that page saying it is superseded and which page is current; its text stays;
   - duplicate: list it only, and leave it to the 合并 button (`project/merge`);
   - hard to find: suggest where the person should move it or what to rename it;
   - no overview: a new overview page under `notes/`, its full text shown with the plan.
3. After the person agrees, carry out each line: `project/resource/append` for a superseded entry (its `title`
   says "superseded" in the page's language), `project/resource/write` for the overview page.
4. Tell the person which pages changed, which duplicates wait for 合并, and which pages you suggest they move or
   recycle on the Project page.

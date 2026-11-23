# Go over all Projects

Look at the whole first; the person then picks the Projects to tidy in detail. Merging, splitting, pausing and
archiving Projects is decided and done by the person, so here you only suggest it.

1. Read the tree with `project/list-projects`. For each Project read its description and status with
   `project/get-project`, and list its pages with `project/resource/list` without reading them.
2. Put every Project in exactly one class:
   - fine;
   - unclear: the description is empty or does not say what is to be achieved;
   - misplaced: under the wrong parent, or doing the same thing as another Project;
   - looks finished: unchanged for a long time, with nothing in progress among its pages;
   - messy: no overview page, or a page list with no visible order.
3. Show the person a list, one line per Project that is not fine: its class, the evidence, what you suggest.
   For a new description or parent, give the full new text. Merging, splitting, pausing and archiving are
   suggestions only. What you cannot judge is listed for the person to decide. If every Project is fine, say so
   and stop.
4. After the person agrees, change descriptions and parents with `project/update-project`.
5. For each Project the person picks for detailed tidying, open `project/organize` and follow it, showing each
   Project's plan separately.
6. Tell the person which Projects changed, which were tidied in detail, and which are left for them to handle
   on the Project page.

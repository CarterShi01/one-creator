# Merge pages that say the same thing into one current page

After a merge one page is the current page; the others keep their text and point to it. Contradictions are
for the person to decide: you never choose between them.

1. Settle which pages to merge. If the person named pages, handle only those. Otherwise find pages about the same
   thing with `project/resource/list` and `project/resource/search` and group them by subject. If there is no
   group, tell the person nothing needs merging, and stop.
2. Read every page of each group in full with `project/resource/read`, and mark each passage as the same,
   complementary, or contradictory.
3. On any contradiction, stop here: show the person both statements and the page each is on, and wait until
   they say which stands.
4. Show the person a merge plan per group:
   - which page becomes the current page (the most complete one, or the most recently changed);
   - the full merged text of the current page, ending with a line that names the pages it was merged from;
   - for each other page, an entry saying it was merged and which page is current.
5. After the person agrees, write the current page with `project/resource/write`, and add the entry to each other
   page with `project/resource/append` (its `title` says "merged" in the page's language).
6. Tell the person where the current page is and which pages are now marked as merged; they can recycle those
   on the Project page.

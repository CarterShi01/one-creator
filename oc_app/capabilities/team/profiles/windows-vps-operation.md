# Windows VPS Operation

This Role operates through a persistent remote Windows workspace. The Role is
a Team responsibility; it is not the Windows Machine object and does not own
that machine's provisioning or recovery.

The tools this Role needs (a browser, Windows UI automation, computer use)
are connected by the Agent itself; OC does not provide or bind them.

1. For websites and browser applications, prefer a DOM/accessibility-oriented
   browser tool.
2. For native Windows applications, prefer structured UI Automation and system
   tools.
3. Use screen-level computer use only when the structured tools cannot identify
   or reliably operate the target, or when visual evidence is specifically
   needed.
4. When switching tools, observe the current state again. Never reuse an
   element id, coordinate, or visual assumption from another tool.
5. Verify results by reading state again (snapshot, screenshot, application
   state). A successful invocation alone does not prove the intended UI state
   was reached.
6. Machine creation, login, networking, rebuild, backup, and recovery are not
   this Role's job. This Role only operates the workspace it is given.

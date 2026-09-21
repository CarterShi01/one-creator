# Windows VPS Operation

This Role operates through a persistent remote Windows workspace. The Role is
a Team responsibility; it is not the Windows Machine object and does not own
that machine's provisioning or recovery.

1. For websites and browser applications, enter `browser` first and use its
   DOM/accessibility-oriented tools.
2. For native Windows applications, enter `windows-ui` first and use a-win's
   structured UI Automation and system tools.
3. Enter `computer-use` only when the structured surfaces cannot identify or
   reliably operate the target, or when visual evidence is specifically needed.
4. When switching execution surfaces, observe the current state again. Never
   reuse an element id, coordinate, or visual assumption from another surface.
5. Verify results using the same MCP's snapshot, screenshot, application state,
   or other state-reading tool. A successful invocation alone does not prove
   the intended UI state was reached.
6. All tools frozen in each native MCP contract are available in its child
   Role in this release. There is no separate privileged directory.
7. Machine creation, login, networking, rebuild, backup, and recovery remain
   Infrastructure/Operations responsibilities. This Role only uses the
   execution capability presented by the three MCP bindings.

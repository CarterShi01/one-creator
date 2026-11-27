# Review Session work across connected Agents

This action reads only Session records already reported to OC. It does not inspect local Agent history, scan for new Sessions, upload content, prepare an archive, approve a plan, or write another resource.

1. Open `work` and use `work/dispatch-status` to enumerate the connected Agents. Use only the client ids it returns; if an Agent has none, say that its Session records cannot be read.
2. For each client id, call `agent/list-sessions` with a limit of 50. Do not call a content-reading or writing Tool. Deduplicate by the returned Session reference if the same row appears more than once.
3. Group the results by what the person needs to do next: scanned candidates not yet prepared, plans awaiting a decision, recently archived records, and records explicitly left unarchived. Give counts per Agent and list at most 20 open items, newest first.
4. For every open item, state the one next page action that applies. Do not perform it. If more than 20 items are open, give the counts and ask the person which Agent to review first.

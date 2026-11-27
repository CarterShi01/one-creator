# See every connected Agent as one fleet

This action is a read-only operational overview. It never changes an Agent, a Task, access, hosting, or a self-description.

1. Open `work` and use `work/dispatch-status` to read the connected Agents and hosting computers. Keep exactly the returned distinctions between online, hosted, waiting for a reminder, and not yet registered. Do not infer reachability from a timestamp alone.
2. For each returned Agent that has a client id, call `agent/read-self-description` with that id. Record whether the self-description exists and whether its skills and connections are empty. If an Agent has no client id, report that its self-description cannot be read; do not guess.
3. Summarize the fleet in a compact table: Agent, kind, computer, present operating state, how it takes work, and self-description state. Then list only actionable exceptions such as an unfinished registration, missing self-description, or hosted computer that is not taking work.
4. Do not disconnect, rename, wake, assign, inventory, or edit anything. Point the person to the relevant Agent when an object-level action is needed.

# Router (Automation)

The Router component of Automation owns three records and nothing else:

- the **seat**: which of a person's connected Agents is their router (中控);
- the **definition**: what that router should do, in versions a person can read and restore;
- **decisions**: what was done with each item that arrived, by whom, under which version.

What arrived lives in the Inbox. What runs lives in Work. The Router reads both through
their public APIs and never the reverse. OC has no model and runs no loop: the router
is the person's own resident Agent, connected over the same MCP as every other Agent
and limited to the `automation` Role while it holds the seat.

Without a router, or when it stops checking in, every item waits for the person.

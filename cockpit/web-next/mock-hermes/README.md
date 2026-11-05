# Independent Hermes mock UI

Build explicitly with `npm run build:mock-hermes`. Output is **dist-mock-hermes**, never the product dist.
The product build has no native chat entry or runtime flag to enable one.

Deploy this artifact separately from Productsite / Console / Workspace and the product Panel.
Serve the artifact at the **same origin** as the private facade. Its client intentionally uses
relative `/api/assistant/**`; `VITE_API_BASE` is not a cross-origin escape hatch.
The build now emits a root index, matching the facade's `/ui/index.html` mount.
Set `HERMES_MOCK_UI_DIST` to the absolute **dist-mock-hermes** directory. Set
`HERMES_MOCK_ORIGIN` to the exact browser origin, without a path or trailing slash.
The generated default port is 8788, not 8768. For an owner-selected local 8768 endpoint,
set `HERMES_MOCK_FACADE_PORT=8768` and `HERMES_MOCK_ORIGIN=http://localhost:8768`
together. This is a configuration example, not a deployed/verified endpoint.

The facade owns only Conversation `/api/assistant/**`, not notebook-assistant, Team,
speech, product login, `/me`, business context injection or acquisition endpoints.
The dedicated UI imports none of those product clients or the old ChatSurface.
It displays native history and **raw native SSE**, not the former Panel-normalized event DTO.
Steer is labeled steer; queue and cursor replay are not advertised. After interruption,
query status; do not automatically resend a turn. Native approval is polled via run status.
The existing Panel relay module is compatibility source only, not a server import.
Mock credentials and Home remain owned by Hermes; do not copy them into product images or installers.

The mock still uses its own native approval conversation. OC business approval, Task, Information,
Notebook and Team truth remains accessed through the same ordinary MCP authorization as every Agent.
No provider start/pause controls are synthesized in the product read-only Provider surface.

Offline protocol check uses the real private facade and actual TypeScript transport with
a fake native HTTP server: the Python check-mock-facade script in the frontend scripts
directory accepts `--http`. Without it, it attempts browser rendering separately.
No live model or Docker is involved. Browser launch currently needs host libnspr4.
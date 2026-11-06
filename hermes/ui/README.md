# Independent Hermes mock UI

From this directory run `npm ci`, `npm run typecheck`, `npm test`, and `npm run build`.
Output is this package's **dist/**, never the product dist. Node >=22.12 is required.
Only React/ReactDOM and the TypeScript/Vite toolchain are installed; no OC workspace,
private shared package, product source alias or neighboring node_modules is needed.
Copy this directory alone anywhere (excluding node_modules/dist), then repeat these commands.
The product build has no native chat entry or runtime flag to enable one.

Deploy this artifact separately from Productsite / Console / Workspace and the product Panel.
Serve the artifact at the **same origin** as the private facade. Its client intentionally uses
relative `/api/assistant/**`; `VITE_API_BASE` is not a cross-origin escape hatch.
The build now emits a root index, matching the facade's `/ui/index.html` mount.
Set `HERMES_MOCK_UI_DIST` to the absolute **hermes/ui/dist** directory. Set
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
The legacy directory archives the former dedicated data contract and retired Panel/UI
source as `.txt`, not runnable modules or test coverage. Generic Agent DTOs stay in OC.
The Vite loader denies source imports outside this package, even when OC is adjacent.
Mock credentials and Home remain owned by Hermes; do not copy them into product images or installers.

The mock still uses its own native approval conversation. OC business approval, Task, Information,
Notebook and Team truth remains accessed through the same ordinary MCP authorization as every Agent.
No provider start/pause controls are synthesized in the product read-only Provider surface.

Offline protocol check uses the real private facade and actual TypeScript transport with
a fake native HTTP server: `python scripts/check-facade.py --http` (aiohttp required).
Set `HERMES_SOURCE_ROOT` to the Hermes source root if it is not this package's parent.
No live model or Docker is involved. HTTP transport validation is not browser rendering.
Browser mode additionally requires an explicitly installed Playwright and host libraries.

`python scripts/verify-independent.py` copies only Hermes UI and the Hermes facade
into a temporary tree, installs from this lock, builds, verifies a real root-external
import fails, restores/rebuilds, and runs the TypeScript fake-upstream HTTP contract.
It prints the evidence directory containing per-step stdout logs and results.json.
It never starts a browser, Docker or a model.
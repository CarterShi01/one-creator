# M7 Assistant + Automation release receipt

> Historical evidence only. This receipt describes the retired Hermes-backed
> native Assistant surface and is not a current OC Core product or route contract.

- Candidate and public release completed: 2026-09-04 (Asia/Shanghai).
- Public revision: `m7-20260904a` at <https://oc-next.enjoyapier.cloud/>.
- Scope: Assistant Chat/Session, Automation Job/run history and Capabilities discovery.
- Product decision: Next owns its interaction and visual model. Legacy is used to align functional origins, Authority
  contracts and irreversible-action boundaries, not as a UI template.
- Acceptance state: published; ready for Founder experience review.

## Delivered behavior

- Chat restores `assistant_session` deep links, creates new Sessions, streams native run events and retains partial
  transcripts through offline/interrupted states. Cursor-bound reconnect is attempted three times; an interrupted stream
  is never presented as complete.
- Running turns expose stop, queue/steer follow-up modes, tool traces, approvals and clarifications. Authentication
  failures and foreground restoration re-probe the principal instead of preserving a false browser session.
- Long Sessions render a bounded 200-message window with progressive history disclosure. The 390px flow moves from the
  Session trail into a focused conversation and keeps the composer above the bottom navigation/safe-area boundary.
- Automation reads list metadata first, then fetches Job bodies, the most recent 50 run records and selected output on
  demand. Create/edit/enable/disable/run/delete use the existing `/api/cron/action` Authority and expose returned audit
  state; confirmation prevents an action from being sent twice.
- Capabilities composes the server's capability and component declarations. Capability, Skill, MCP and Plugin labels are
  assigned only from explicit server kinds; unknown declarations remain Component/Dependency rather than being guessed
  from names. Source, owner and availability remain visible, and management stays with the declared owner.
- All three M7 Surfaces use a workpaper/instrument visual language designed for Next rather than copying Legacy UI.

## Streaming and network evidence

- The Next nginx `/api/` route uses HTTP/1.1, 3600-second read/send timeouts and `proxy_buffering off`; the deployed
  Beijing configuration was inspected after activation.
- The panel relay returns `text/event-stream`, `cache-control: no-store` and `x-accel-buffering: no`, and applies stream
  backpressure. The browser parser accepts CRLF framing, trailing frames and reconnect cursors.
- Specialized journeys cover empty SSE disconnects, status reconciliation, partial-state retention, approval,
  clarification, steer messages, new-Session routing, 1000-message history, Automation validation/receipts and 401
  principal refresh.

## Verification evidence

- `npm run verify` passed: strict TypeScript/Vite build, architecture lint, 25-Surface/55-action/37-route migration
  validation, 7 core tests, Storybook build, 24 Chromium end-to-end journeys and 24 desktop/mobile Axe scenarios with
  zero critical or serious violations.
- Ten M7-specific end-to-end journeys passed. The 1000-message Session retains a 200-message initial DOM window, and all
  retained M1–M6 journeys remain green.
- Production JS + CSS: 894,476 raw bytes; 171,743 gzip bytes.
- Firefox 155 manual review at 1440px and 390px reported zero console errors/warnings and no horizontal page overflow.
  Evidence: `../output/playwright/m7/chat-firefox-desktop-1440.png`,
  `../output/playwright/m7/chat-firefox-mobile-390.png`,
  `../output/playwright/m7/automation-firefox-desktop-1440.png`, and
  `../output/playwright/m7/capabilities-firefox-desktop-1440.png`.
- Local and Beijing `index.html` SHA-256 match at
  `58e3a1fa1fd8ccd4e017d1c49f5d14e7554b942b0c162f8f0128431140a1b3bf`.
- Public root, Assistant deep link and a non-root SPA deep link expose `m7-20260904a`; `/api/health` is healthy. Public
  Firefox preserved the Capabilities deep link through admission and reported zero console errors/warnings.
- Legacy <https://oc.enjoyapier.cloud/> remains HTTP 200 with title `oc-cockpit`.
- Atomic pointer is `releases/m7-20260904a`; `m6-20260904a` and all earlier milestone revisions remain retained.

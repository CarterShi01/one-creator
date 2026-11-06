---
doc: research
title: "ContextOctopus Website V1 Implementation Plan"
last_reconciled: "2026-11-06"
---

# ContextOctopus Website V1 Implementation Plan

> ⚠️ **历史调研档**：本文冻结 Website V1 的一次性实施计划；现行行为以代码与当前设计文档为准。

Status: V1 implemented; temporary public route live; canonical TLS pending ICP filing
Language: English is authoritative
Product owner: one-creator
Target: production-quality public marketing website

## 1. Objective

Create the first public English website for ContextOctopus. The website must
explain the product in under ten seconds, demonstrate the product's defining
handoff behavior, establish the Personal-to-Organization commercial path, and
provide an honest route into the current product without claiming unfinished
capabilities.

The page is not a complete company website and is not an architecture manual.
It is the first durable expression of the product brand.

## 2. Product thesis

Primary headline:

> Keep the work. Change the agent.

Product descriptor:

> The shared work brain for AI agents.

Supporting explanation:

> ContextOctopus keeps projects, tasks, decisions, and expert teams in one
> durable work system. Connect Claude, Codex, Hermes, or any MCP agent—and let
> each one continue from the same state.

The website must make these boundaries explicit:

- ContextOctopus does not replace the user's agent or its conversation UI.
- Agents own thinking, conversation, and execution.
- ContextOctopus owns durable Project, Work, Decision, Approval, Deliverable,
  and Expert Team state.
- The web product is a control room and system of record, not another chat
  destination.

## 3. Audience and conversion

### Primary audience

Individual AI power users who already use one or more of Claude Code, Codex,
Hermes, or another MCP-compatible agent and lose continuity across sessions,
tools, or projects.

### Secondary audience

Team and company operators who need the same durable work model across people,
machines, shared resources, permissions, and governed execution.

### Primary conversion

V1 uses a configurable primary action:

- `Join the personal alpha` while self-service onboarding is incomplete.
- `Start free` after the complete self-service path is verified.

The default build must not invent an email capture or claim immediate access.
The action URL is configured at build time.

### Secondary conversion

`See how it works` scrolls to the product model. Enterprise interest is handled
only in the commercial section through a configurable contact URL.

## 4. Information architecture

The homepage contains seven deliberate regions:

1. **Header** — brand, Product, Use cases, Docs, Pricing, GitHub, Sign in, and
   one primary action.
2. **Hero** — headline, concise product explanation, agent compatibility, and
   the interactive Agent Handoff visual.
3. **Boundary** — agents versus ContextOctopus responsibilities.
4. **Core product** — Projects, Work, and Expert Teams as three connected
   parts of one system rather than a generic feature-card grid.
5. **Evidence-to-expertise** — a signature use case showing how source material
   becomes a reviewed Expert Team and returns to real work.
6. **Control room** — active work, blockers, approvals, and deliverables.
7. **Commercial path and closing** — Personal Free versus Organization Paid,
   followed by one final action.

V1 includes small, honest legal placeholder pages only when they can state the
actual marketing-site behavior. It does not publish generic legal boilerplate
as if it were reviewed counsel.

## 5. Visual direction

### Signature

The memorable visual is the **persistent work spine**: multiple agent ports
connect to the same Project/Work/Expert record. The active agent changes; the
record and progress do not.

This is the only prominent animation. Other motion is limited to functional
state changes and restrained reveal transitions.

### Color tokens

| Token | Value | Use |
| --- | --- | --- |
| Cloud | `#F5F7FA` | Primary canvas |
| Paper | `#FFFFFF` | Product surfaces |
| Ink | `#171A2B` | Primary text |
| Aubergine | `#49384F` | Brand depth and dark sections |
| Signal Coral | `#FF6652` | Active connection and primary action |
| Tidal Blue | `#4E8790` | Durable state and supporting information |
| Line | `#DCE1E8` | Structure and dividers |

No decorative gradients. Coral is scarce and always indicates connection or
action. Aubergine replaces the generic green/cream treatment common in nearby
products.

### Typography

- Display: Schibsted Grotesk Variable
- Body: Source Sans 3 Variable
- Utility and state: IBM Plex Mono

Fonts are self-hosted through pinned packages. The fallback stack remains
usable before font loading.

### Layout

- Maximum content width: 1280px.
- Reading measure: 640–720px.
- Desktop type scale: 76–88px hero, 48–64px section headings.
- Mobile type scale: 46–56px hero, 34–42px section headings.
- Section spacing: 112–160px desktop, 72–96px mobile.
- Surface radius: 6–10px. Pills are reserved for status.
- Product illustrations use the product's own nouns and states; no generic AI
  stars, brains, bots, mesh globes, or 3D blobs.

## 6. Content rules

- Use plain English and active voice.
- Name Project, Work, Decision, Approval, Deliverable, and Expert Team.
- Do not expose Contexture, ExpertCompose, Prefect, Omnigent, ScopeBinding, or
  internal repository boundaries on the homepage.
- Do not claim customer counts, productivity percentages, certifications, or
  compatibility that has not been verified.
- Do not use fake customer logos or testimonials.
- Avoid `AI ecosystem`, `agent OS`, `autonomous workforce`, `revolutionary`,
  `supercharge`, and `unlock`.
- Keep a maximum of two actions in any viewport region.

## 7. Technical implementation

Create a new `website/` package inside one-creator with:

- semantic HTML;
- CSS with explicit design tokens and responsive layout;
- minimal JavaScript for navigation, active handoff state, scroll behavior,
  and reduced-motion-safe reveals;
- Vite as the build tool;
- pinned self-hosted font packages;
- favicon, social card, robots, and sitemap;
- build-time URLs for app, docs, GitHub, contact, and primary action;
- no tracking, cookies, forms, account state, or backend credentials in V1.

The marketing site is independently deployable but remains in one-creator.
It must not import Cockpit application code or change the signed-in product's
current routes.

## 8. Accessibility and responsive acceptance

- Semantic landmarks and heading order.
- Skip link and visible keyboard focus.
- Full keyboard access for the mobile menu and handoff selector.
- WCAG AA contrast for text and controls.
- A static, complete experience when JavaScript is disabled.
- `prefers-reduced-motion` disables automatic agent rotation and reveal motion.
- Touch targets of at least 44px.
- No horizontal overflow at 320px width.
- Layout verified at 390px, 768px, 1280px, and 1440px widths.

## 9. Performance and metadata acceptance

- Production build completes without warnings caused by the website package.
- No remote runtime font dependency.
- No autoplay video.
- Hero illustration is DOM/CSS/SVG, not a large raster asset.
- Page title, description, canonical placeholder, Open Graph metadata, favicon,
  robots, and sitemap are present.
- All external links use safe target/rel behavior where appropriate.

## 10. Verification sequence

1. Install pinned website dependencies.
2. Build the production bundle.
3. Serve the production build locally.
4. Inspect the semantic snapshot in a real browser.
5. Capture desktop and mobile screenshots.
6. Test mobile navigation and all internal anchor actions.
7. Verify handoff selector behavior and reduced-motion fallback.
8. Check keyboard focus, horizontal overflow, missing assets, and console errors.
9. Critique the first visual pass against the brief.
10. Make a second visual and copy pass.
11. Rebuild and repeat the browser checks.
12. Record final configuration and deployment instructions.
13. Publish an immutable release to the existing public edge.
14. Bootstrap an isolated Nginx virtual host and Let's Encrypt certificate.
15. Review the HTTPS site in desktop and mobile browsers, then repeat the
    build, release, and review loop for any defect found.

If the canonical domain is externally blocked pending ICP filing, an explicit
temporary deployment below the existing Cockpit origin is acceptable only when
it leaves Cockpit's root, authentication, API, and assets unchanged. This
fallback is not the intended final product entry and must remain removable.
Its release uses relative asset URLs so it is not coupled to the temporary path.

## 11. Explicit non-goals

- Reorganizing one-creator's existing application code.
- Merging ExpertCompose into one-creator.
- Implementing product authentication or billing.
- Publishing unreviewed legal claims.
- Creating a CMS, blog, analytics pipeline, or localization framework.
- Redesigning the signed-in Cockpit.

## 12. Definition of done

The goal is complete only when:

- the English site is implemented in `website/`;
- the production build passes;
- desktop and mobile browser screenshots have been reviewed and improved;
- navigation, handoff interaction, reduced motion, and responsive behavior have
  been checked;
- README and environment configuration explain local use and deployment;
- the live domain serves the reviewed release over HTTPS, redirects `www` to
  the canonical origin, and can roll back without rebuilding;
- unrelated working-tree changes remain untouched;
- the delivered page visibly expresses ContextOctopus rather than a generic AI
  landing-page template.

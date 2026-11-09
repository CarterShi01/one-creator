/**
 * The ContextOctopus logo: one octopus whose raised arm holds a coral dot.
 *
 * The geometry is defined once in `tools/brand/mark.mjs` and repeated here
 * verbatim; `tools/verify-contextoctopus-visual-contract.mjs` fails when the
 * two differ. The octopus takes its colour from CSS `color` (Trace by default,
 * the bright Trace on dark surfaces); the dot is always Pulse.
 */
export function BrandMark({ className = "" }: { readonly className?: string }) {
  return <svg
    className={`oc-brand-mark ${className}`.trim()}
    viewBox="0 0 64 64"
    aria-hidden="true"
  >
    <path fill="currentColor" fillRule="evenodd" d="M15 23a16 16.5 0 1 0 32 0a16 16.5 0 1 0-32 0zM22.3 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0zM34.7 24.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0z" />
    <path fill="none" stroke="currentColor" strokeWidth="5.4" strokeLinecap="round" d="M19 31C15 38 9 40 5.5 35M43 30C47 35 54.5 33.5 56 25.5M24 35C23 43 18 48 11.5 48M38 35C39 43 44 48 50.5 48M29 36C29 44 27.5 50 22.5 54.5M33 36C33 44 34.5 50 39.5 54.5" />
    <circle className="oc-brand-mark__pulse" cx="56.5" cy="19" r="4" fill="#ff6652" />
  </svg>;
}

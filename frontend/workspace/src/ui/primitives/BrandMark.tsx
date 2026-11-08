export function BrandMark({ className = "" }: { readonly className?: string }) {
  return <svg
    className={`oc-brand-mark ${className}`.trim()}
    viewBox="0 0 40 40"
    aria-hidden="true"
  >
    <circle className="oc-brand-mark__core" cx="20" cy="20" r="7.5" />
    <path d="M20 2.8v7M20 30.2v7M2.8 20h7M30.2 20h7M7.8 7.8l4.9 4.9M27.3 27.3l4.9 4.9M32.2 7.8l-4.9 4.9M12.7 27.3l-4.9 4.9" />
    <circle className="oc-brand-mark__pulse" cx="32.2" cy="7.8" r="2" />
  </svg>;
}

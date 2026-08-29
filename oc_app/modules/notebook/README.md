# Notebook authority

The Notebook module owns notebook refs, capture/query semantics, and the
Markdown/Git adapter contract. Content custody is selected explicitly through
`OC_NOTEBOOK_DIR`; this source tree is never a fallback vault.

The SilverBullet serving provider lives in `providers/silverbullet/`. Its index
is derived and may be rebuilt; notebook content remains in the configured
Markdown/Git vault. Deployment and folding/import operations live beside this
module under `operations/`.

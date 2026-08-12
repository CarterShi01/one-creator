"""brain-mcp · projection/adapters — read-only adapters over each source of truth.

Each module does exactly one thing: fetch what the existing public read surface
already produces. **Never writes, never patches, never mutates the callee.** All
imports are **lazy** and allowed to raise — raising on a bare host (no hermes/docker)
is expected; `snapshot.probe()` catches it and marks that source `ok:false` while the
other sources keep producing normally (availability of one source doesn't gate the
rest).
"""

"""External capability a profile can reach, one hand-written Tool per operation.

Everything here goes out through one gateway held open by Channels, so the
credential for a third-party service is custodied in one place instead of being
distributed to every hand.

**Only the operations a profile actually uses are written.** Upstream servers
expose thirty-odd tools apiece; writing three is what narrows the surface to
three, and no separate allow-list is needed to say so. The wrapper is written by
hand rather than generated from an upstream catalog because the description and
the parameter names are what the model reads to choose — and those should be
ours, in our words, not whatever the upstream author wrote for a different
audience.

Two kinds of external capability deliberately do **not** appear here:

* what has to run on the same machine as the working tree — `serena` and
  `codebase-memory` bite the checkout, so they stay registered on the hand and
  the host owns the grant;
* the remote hand bridges marked `substrate` — `a-browser`, `a-cu`, `a-win` —
  which are how one hand drives another, not a service a profile calls.
"""

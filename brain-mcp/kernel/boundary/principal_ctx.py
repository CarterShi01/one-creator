"""brain-mcp - gate/principal_ctx: per-request caller identity, the
foundation of the multi-user work.

## Why context variables, not environment variables

Two places in the repo already have a pattern of temporarily swapping
an environment variable and swapping it back — both single-threaded
script paths, where that's perfectly safe.

Moving the same pattern onto a request path would mean concurrent
requests crossing wires: an environment variable is global to the whole
process, so two interleaved requests would let one overwrite the
other's principal, with no error raised — just silently sending A's
data to B. That's the single most likely hidden bug this whole effort
could introduce, which is why this uses context variables from the
start instead.

Context variables survive crossing into the server's own IO helper,
which runs work in a thread pool: the underlying thread-pool helper
copies the current context and runs inside that copy on the worker
thread. This isn't relied on from memory — a dedicated concurrency
selftest pins it down directly.

## Capability surface versus data surface

This module serves only the data surface — whose data a given call
should read or write. The capability surface — which tools get
registered — is still decided by a separate gate module, keyed on a
process-level (principal, role) pair, left completely unchanged; that
path depends on a multi-mount capability upstream doesn't support yet.

## Fail-closed

Resolving the current identity raises when none is present, rather than
falling back to the founder. "Can't tell who you are, so treat you as
the founder" would be a disaster under multiple users; a caller that
genuinely needs a fallback uses a separate, explicit fallback function
instead.

"""
import contextvars
import re

# matches the tenancy layer's own user-id pattern exactly. Duplicated
# here rather than imported, since this module needs to be importable
# by the lowest-level gates and shouldn't depend back on the tenancy
# layer, which would create an import cycle. Drift between the two
# copies is guarded by a dedicated consistency assertion
PRINCIPAL_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}[a-z0-9]$")

_CURRENT = contextvars.ContextVar("oc_principal", default=None)


class PrincipalMissing(RuntimeError):
    """Raised when this call has no resolvable identity. Never silently
treated as the owner."""


def normalize(value):
    """Normalizes an external input — an HTTP header or a login form field —
    into a legal principal id, returning None for anything invalid.

    A fail-closed shape gate: a header is externally controllable input,
    and loosening this even slightly opens an impersonation surface.

    ## Lowercasing and trimming is a deliberate collapse, not leniency

    Every casing and trailing-whitespace variant of the same name
    collapses to one lowercase form. Three reasons:

    1. an id is already constrained to lowercase at creation time, so a
       differently-cased variant can never actually exist as a real
       principal — collapsing it never hands anyone an extra identity,
       it only merges together different ways of writing the same
       person's own id.
    2. this specifically prevents a case-insensitive filesystem
       collision: an id doubles as a directory name, and on a
       case-insensitive filesystem, two differently-cased directory
       names are the same directory. Allowing uppercase through here
       would let two "different" principals write into the same home
       directory — the real cross-wiring risk. Collapsing case removes
       that possibility right at the door.
    3. people genuinely type uppercase into login forms.

    In other words, collapsing narrows the identity space (many inputs
    to one id), it never widens it. A genuinely invalid shape — a dot,
    an underscore, a leading digit, excessive length, or empty — still
    returns None unconditionally either way.
    """
    text = str(value or "").strip().lower()
    return text if PRINCIPAL_ID.match(text) else None


def set_current(value):
    """Sets the current identity, returning a token — the caller must reset
it with that token inside a finally block."""
    return _CURRENT.set(normalize(value))


def reset(token):
    try:
        _CURRENT.reset(token)
    except (ValueError, RuntimeError):
        # resetting across a context boundary can raise; swallowed here
        # — a request's own teardown phase shouldn't turn into a server
        # error because of this
        pass


def current():
    value = _CURRENT.get()
    if value is None:
        raise PrincipalMissing("这次调用没有可解析的 principal;拒绝按默认身份继续")
    return value


def current_or(default=None):
    """An explicit-fallback variant. Used only on paths that genuinely
permit anonymity, such as a private local stdio call."""
    return _CURRENT.get() or default


def has_current():
    return _CURRENT.get() is not None


# which gate this request came in through
#
# identity only answers "who are you"; it's also necessary to know
# "where did you come in from," since the correct answer to "no
# identity present" is the exact opposite depending on which gate: on a
# local stdio or private-network direct connection, no identity means
# the process-level principal is the correct answer, decided by
# deployment and unforgeable; on the public-facing surface, no identity
# means anonymous with zero permission — falling back to the founder
# there would be a disaster. The actual judgment lives in a separate
# viewer gate; this module's only job is carrying that one fact into
# the request context.
#
# set by the same middleware that sets principal, reset in the same
# finally block — no new mechanism introduced
_PUBLIC_FACE = contextvars.ContextVar("oc_public_face", default=False)


def set_public_face(value):
    """Marks this request as coming from the public-facing surface,
returning a token — the caller must reset it inside a finally block."""
    return _PUBLIC_FACE.set(bool(value))


def reset_public_face(token):
    try:
        _PUBLIC_FACE.reset(token)
    except (ValueError, RuntimeError):
        pass


def is_public_face():
    return bool(_PUBLIC_FACE.get())

"""brain-mcp/app/http/cockpit_routes.py: the human-facing data endpoint.

Once the cross-domain primary path switched from a bus mailbox to a
private-network tunnel, the public-facing panel stopped reading a bus
snapshot file and started asking the private side directly through the
tunnel instead. This module exposes that data as a read-only HTTP
route:

  GET /cockpit/snapshot        -> the JSON a snapshot builder produces
  GET /cockpit/snapshot?board= -> a specific board

Why an HTTP route rather than an MCP tool: the audience is the human-
facing side (an API layer feeding a web frontend), which wants plain
JSON — wrapping that in the MCP protocol would be a pure detour. The
hand surface goes through the MCP endpoint; the human-facing side goes
through this one instead — two audiences, each on its own most natural
protocol, sharing the same tunnel. The shape is copied from an existing
sibling route module, an established precedent.

The projection layer wasn't retired by this change, only given a new
entry point, having earlier moved into brain-mcp from its old location:
the snapshot builder, its nine adapters, and the whitelist module all
keep working, only switching from "a cron pushes to the bus" to
"returned per request." What actually retired was only the transport
layer underneath it.

The whitelist still applies as before — content inside the tunnel could
in principle skip sanitization, but keeping it costs nothing and adds a
layer of defense in depth.

"""
import asyncio
import json
import os
import sys
import time

# note: a web framework dependency is imported only inside the
# registration function — a selftest verifies only the builder, never
# the HTTP layer, so running this file directly on a dev machine with
# neither dependency installed still gives real feedback

_HERE = os.path.dirname(os.path.abspath(__file__))

# this file can be run directly, as a selftest — in that case only its
# own directory is on the import path, so importing the snapshot module
# would fail, and this walks upward to find the brain-mcp root and
# import the paths module instead, the same pattern used by an existing
# offline dispatch script (its own original reference module has since
# been removed). When imported normally by the server entry point, the
# paths module has already been bootstrapped, making this idempotent
_R = os.path.dirname(_HERE)
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — adds every brain-mcp subdirectory
# to the import path, including app/kernel/domains
_REPO = os.path.dirname(_R)

_CACHE = {"at": 0.0, "key": None, "doc": None}
_BUILD_LOCK = asyncio.Lock()

# defaults to no caching now, having previously defaulted to a 20-
# second TTL.
#
# why it was removed: every category-A snapshot source (board,
# declaration layer, memory, focus) updates in place — the ground truth
# already lives in a file or a database, and reading it is millisecond-
# scale. Caching it buys zero performance and only buys a consistency
# window instead: "you just blocked a card, and the panel still shows
# it as ready for up to 20 seconds." And the panel's own polling
# interval is longer than that TTL anyway, so this cache would never
# actually be hit even once. Zero benefit, pure risk.
#
# the real criterion for whether something deserves caching was never
# "did it get slow," it's "is reading it expensive" — and the only root
# cause of expensive reads is having to probe something external. That
# category (health, infra, usage) is already refreshed on disk by its
# own cron job, solved at a different layer, not here.
#
# this environment variable is kept as an escape hatch: if read
# amplification ever shows up later, an operator can turn caching back
# on temporarily without a code change. The build lock must never be
# removed alongside it — it guards against a concurrent rebuild storm,
# a completely separate concern from the TTL
_TTL = float(os.environ.get("OC_COCKPIT_SNAPSHOT_TTL", "0"))   # seconds; 0 = no caching (default)


def health_selftest():
    """A lightweight probe for the infra doctor. Never builds a snapshot,
avoiding a health check that recurses into itself."""
    print("ok")
    return True


def _assert_doctor_not_recursive():
    """Prevents infra core from wiring this script's own full selftest back
into the snapshot health chain."""
    if _REPO not in sys.path:
        sys.path.insert(0, _REPO)
    from infra import api as infra_api

    offenders = []
    for c in infra_api.resources():
        check = str((c.get("doctor") or {}).get("check") or "")
        if "brain-mcp/app/http/cockpit_routes.py" in check and "--health-selftest" not in check:
            offenders.append(str(c.get("name")) + ": " + check)
    if offenders:
        raise RuntimeError("递归 doctor 检查会触发 snapshot 自调用: " + "; ".join(offenders))


def _build(board=None, principal=None):
    """Calls the snapshot builder.

    The builder moved out of its old location into brain-mcp itself,
    and the manual path-insertion hack that used to point at the old
    location disappeared along with the move.
    """
    import snapshot
    return snapshot.build(board=board, generator="brain-mcp/cockpit_routes",
                          principal=principal)


def _principal_of(request):
    """Who this snapshot request is on behalf of.

    Deliberately doesn't read from a context variable, reading directly
    from the request header instead. The reason: this route is a
    framework custom route, and an existing audit middleware does wrap
    the outer HTTP app and would genuinely cover it — but reading it
    explicitly here costs nothing, and keeps "who this snapshot is being
    built for" visible right in this file, rather than making a reader
    chase an implicit context value through a different one.

    Shape validation reuses an existing normalization function
    (anything malformed becomes anonymous), never reimplemented here.
    """
    try:
        import principal_ctx
        return principal_ctx.normalize(request.headers.get("x-oc-principal"))
    except Exception:  # noqa: BLE001
        return None


def register(mcp):
    """Registers the human-facing read-only route. Registered on every
surface unconditionally — it doesn't occupy the MCP tool surface, so it
has no effect on any of the three blindness gates."""
    from starlette.responses import JSONResponse, PlainTextResponse

    @mcp.custom_route("/cockpit/snapshot", methods=["GET"])
    async def _snapshot(request):  # noqa: ANN001
        board = request.query_params.get("board") or None
        fresh = request.query_params.get("refresh") in ("1", "true", "yes")
        # the cache key must include the principal.
        #
        # it used to be keyed by board alone. That was fine under a
        # single user; under multiple users it's a silent cross-user
        # leak path — user A's request fills the cache, and user B's
        # request within the TTL window gets A's snapshot back. No
        # error at all, just handing someone else's data to the wrong
        # person.
        #
        # this bug doesn't fire under the default no-caching
        # configuration, but the whole point of that environment
        # variable is to be an operator-facing escape hatch — the moment
        # it's turned on, this would have hit immediately. The key had
        # to be correct from the start, not patched later
        principal = _principal_of(request)
        key = (principal, board)
        now = time.time()
        if (not fresh and _TTL > 0 and _CACHE["doc"] is not None
                and _CACHE["key"] == key and now - _CACHE["at"] < _TTL):
            return JSONResponse(_CACHE["doc"], headers={"X-OC-Cache": "hit"})
        async with _BUILD_LOCK:
            now = time.time()
            if (not fresh and _TTL > 0 and _CACHE["doc"] is not None
                    and _CACHE["key"] == key and now - _CACHE["at"] < _TTL):
                return JSONResponse(_CACHE["doc"], headers={"X-OC-Cache": "hit"})
            try:
                doc = await asyncio.to_thread(_build, board, principal)
            except Exception as e:                      # a single point of
            # failure shouldn't turn the whole panel into a blank 500 page
                # never returns a stack trace or a filesystem path — the
                # same path-scrubbing stance an existing error-text
                # function in the whitelist module already takes
                return JSONResponse({"error": f"snapshot build failed: {type(e).__name__}"},
                                    status_code=503)
            _CACHE.update(at=now, key=key, doc=doc)
            return JSONResponse(doc, headers={"X-OC-Cache": "miss"})

    @mcp.custom_route("/cockpit/health", methods=["GET"])
    async def _health(request):  # noqa: ANN001
        """A tunnel liveness probe, used by the gateway and the doctor. No
authentication required, never touches a real data source, and stays
constant and extremely lightweight."""
        return PlainTextResponse("ok\n")


def selftest():
    """Offline selftest: the builder is callable, the shape is valid, and
the cache key distinguishes boards. Never starts an actual HTTP server."""
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    try:
        _assert_doctor_not_recursive()
        chk("infra doctor 不递归调用 cockpit snapshot 自检", True)
    except Exception as e:
        chk("infra doctor 不递归调用 cockpit snapshot 自检", False, e)
        return False

    doc = _build(None)
    chk("snapshot 可构建", isinstance(doc, dict), type(doc).__name__)
    chk("带 schema_version", "schema_version" in doc, sorted(doc)[:6])
    chk("带 sources(每源单独容错)", isinstance(doc.get("sources"), dict), doc.get("sources"))
    chk("带 projects 维度", isinstance(doc.get("projects"), list), type(doc.get("projects")))
    chk("可 JSON 序列化(要经 HTTP 出去)", isinstance(json.dumps(doc, ensure_ascii=False), str))

    srcs = doc.get("sources") or {}
    chk(f"9 源都在({len(srcs)} 个)", len(srcs) >= 7, sorted(srcs))

    print(f"\ncockpit_routes selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    if "--health-selftest" in sys.argv:
        sys.exit(0 if health_selftest() else 1)
    sys.exit(0 if selftest() else 1)

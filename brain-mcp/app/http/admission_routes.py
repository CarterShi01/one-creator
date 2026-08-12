"""brain-mcp/app/http/admission_routes.py — the admission-list endpoint.

## What it replaces

The admission list used to travel this path (an earlier, pre-tunnel design):

    admission.py generate/revoke
      -> dump_bundle.py writes bus `bundles/admission.json`
        -> git push -> GitHub
          -> gateway does git fetch + git show to read it

Back then there was no connection at all between the private domain and the public
network, so using a neutral git repo as a mailbox was the only way to get through. Once a
tailnet tunnel was set up, that premise disappeared -- keeping a whole separate repo, a
deploy key, and a 10-minute cron job around just to ship a list of sha256 hashes is pure
leftover complexity. (Those two scripts have since been deleted.)

Now the gateway just asks the brain directly:

    GET /admission -> {"keys": ["<sha256>", ...]}

This incidentally fixes a real bug: under the old path, revoking a token via
`admission.py revoke` could take up to **10-minute cron + 60-second cache** before it
actually took effect. Making someone wait up to 10 minutes for a revoked token to stop
working isn't reasonable. Now the worst case is 60 seconds (the gateway-side cache); the
change is effective the moment the source changes.

## Why this route isn't in the gateway's whitelist

The gateway's ALLOW list is `["/mcp", "/cockpit/", "/bundle/", "/oc"]` -- `/admission` is
deliberately not in it: it's something the gateway needs for itself, not something meant
for hands. Hands shouldn't be able to pull the admission list.

The list contains only hashes, never plaintext (plaintext exists only for the single
moment `generate()` returns it), so even a leak couldn't be used directly; but there's no
reason to make it reachable anyway -- one fewer exit is one less attack surface.

## Who can call it

Only whoever can reach `:8932`, which is pinned down by the tailnet ACL
(`tag:public-gw -> tag:brain:8932`). The gateway's identity has already been authenticated
at the network layer, so stacking a git deploy key on top would just be a redundant trust
mechanism.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402 -- puts every brain-mcp subdirectory on the path (app/kernel/domains included)


def _admission():
    """The admission module -- the single source of truth; this module just forwards to it
    rather than implementing a second copy.

    It used to live under `dumper/`, which required a manual `sys.path.insert` to reach;
    it has since moved to `kernel/boundary/` (which is exactly what it is -- a boundary),
    mounted via `_paths.py` for a flat import.
    """
    import admission  # noqa: E402  kernel/boundary/admission.py
    return admission


def public_keys():
    """The hash list of not-yet-revoked keys. Its shape matches
    `kernel/boundary/admission.py::export_public()` exactly -- the public-facing
    `shared/admission.ts` parses it against that shape, and changing the source doesn't
    change the contract."""
    return _admission().export_public()


def register(mcp):
    """Mount the admission list as a read-only route. starlette is imported here rather than at module scope, for the same reason as cockpit_routes."""
    from starlette.responses import JSONResponse

    @mcp.custom_route("/admission", methods=["GET"])
    async def _admission_list(request):  # noqa: ANN001
        # No caching here: the list is tiny (one line of JSON), and a revocation needs
        # to take effect as fast as possible -- saving a few milliseconds here would cost
        # revocation latency, which isn't a good trade. The gateway already has its own
        # 60s cache, which is enough to throttle request frequency.
        try:
            doc = public_keys()
        except Exception as e:
            # If the list can't be read, this must NOT return an empty list: the
            # public-side fail-closed logic would treat that as "zero valid keys," and
            # every hand would get a mass 401 when the real cause is a file-read failure
            # on the private side -- this has to surface as an error so the gateway can
            # tell "the list is empty" apart from "the list couldn't be read."
            return JSONResponse({"error": f"admission unavailable: {type(e).__name__}"},
                                status_code=503)
        return JSONResponse(doc, headers={"cache-control": "no-store"})


def selftest():
    """Offline selftest: the list can be fetched, its shape is valid, and it contains only hashes, never plaintext. Doesn't start an HTTP server."""
    ok = []

    def chk(desc, cond, got=None):
        print(("  ✓ " if cond else "  ✗ ") + desc + ("" if cond else f"  | got: {got!r}"))
        ok.append(bool(cond))

    doc = public_keys()
    chk("清单可取", isinstance(doc, dict), type(doc).__name__)
    chk("形状是 {keys:[...]}", isinstance(doc.get("keys"), list), sorted(doc))

    keys = doc.get("keys") or []
    chk("每项都是 64 位 hex(sha256)",
        all(isinstance(k, str) and len(k) == 64 and all(c in "0123456789abcdef" for c in k) for k in keys),
        keys[:2])

    # A plaintext leak is this route's one fatal failure mode, so it's checked in isolation: none of the private-side list's fields may leak through
    raw = _admission().list_entries()
    leaked = [f for f in ("label", "issued_at", "revoked", "token", "plain") if f in json.dumps(doc)]
    chk("不含 label/issued_at/revoked 等私域字段", not leaked, leaked)
    chk("撤销的 key 不出现在清单里",
        all(e["hash"] not in keys for e in raw if e.get("revoked")),
        [e.get("label") for e in raw if e.get("revoked")])

    chk("可 JSON 序列化(要经 HTTP 出去)", isinstance(json.dumps(doc), str))

    print(f"\nadmission_routes selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    sys.exit(0 if selftest() else 1)

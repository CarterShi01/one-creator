"""brain-mcp/app/http/bundle_routes.py — the distribution endpoint (brain-mcp's read-only GET
routes).

A production endpoint, decided on deliberately: it reuses the existing hand<->brain trust line with
zero new components, stays inside the tailnet private domain, and every bundle is secret-free (scanned
at build time). Hands pull their equipment from the unified MCP service via `oc`; a
founder on the same machine takes a fast path that skips HTTP entirely.

  GET /oc                     -> the oc client script (`curl http://<brain>/oc | sh` is step one of
                                  onboarding)
  GET /bundle/<hand>          -> target release tar (pulled by oc join/sync; pre-built by build_release.py)
  GET /bundle/<hand>/manifest -> <hand>.manifest.json (used by sync to decide it's a no-op)

Read-only GET; a hand whitelist blocks path traversal; a missing file (bundle not yet built) returns
404 without leaking internal paths.
"""
import os

from starlette.responses import PlainTextResponse, Response

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
_REPO = os.path.dirname(_BRAIN)
_HANDS = {"cc": "claude-code", "codex": "codex", "hermes": "hermes"}


def _team_dir():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_TEAM_DIR", os.path.join(_REPO, "team"))))


def _bundles_dir():
    return os.path.abspath(os.path.expanduser(os.environ.get(
        "OC_DISTRIBUTION_RELEASES", os.path.join(_REPO, "distribution", ".gen", "releases"))))


def _serve_file(path, media_type):
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return Response(f.read(), media_type=media_type)
    return PlainTextResponse("not found\n", status_code=404)


def register(mcp):
    """Mounts the three read-only routes onto FastMCP's underlying HTTP app. Served to every surface (worker/cockpit alike), since bundles carry no secrets."""

    @mcp.custom_route("/oc", methods=["GET"])
    async def _oc(request):  # noqa: ANN001
        # Dynamically stamps its own origin into the script (the root fix for a whole class of
        # earlier bugs): the client's POSIX preamble reads __OC_SRC_URL__ to install itself into
        # ~/.local/bin, and derives its OC_BRAIN/OC_TS_IP defaults by working backward from that same
        # URL -- so `curl <brain>/oc | sh` installs everything in one line.
        # The product CLI belongs to the repository-wide distribution boundary,
        # not to Team's declaration compiler.  OC_TEAM_DIR remains relevant only
        # for the generated bundles served below.
        path = os.path.join(_REPO, "distribution", "cli", "oc")
        if not os.path.isfile(path):
            return PlainTextResponse("not found\n", status_code=404)
        with open(path, "rb") as f:
            body = f.read()
        # A request arriving through the public gateway must be stamped with the gateway's own
        #   public address, never this machine's tailnet address. The gateway strips Host on forward
        #   (it's a hop-by-hop header), so what this handler would otherwise see is the tailnet
        #   endpoint -- stamping that in would hand a public-facing hand an address it can never
        #   reach, and the resulting error would point at the network layer, sending debugging in the
        #   wrong direction. `X-OC-Public-Base` is injected by the gateway from its own configuration
        #   (never forwarded from the client's Host, so it can't be spoofed), and the gateway strips
        #   it from any client request first. No header present means a direct connection (inside the
        #   tailnet), so request.url is used as-is.
        pub = request.headers.get("x-oc-public-base", "").strip().rstrip("/")
        src = (pub + "/oc") if pub.startswith(("http://", "https://")) else str(request.url)
        body = body.replace(b"__OC_SRC_URL__", src.encode())
        return Response(body, media_type="text/x-shellscript")

    @mcp.custom_route("/bundle/{hand}", methods=["GET"])
    async def _bundle(request):  # noqa: ANN001
        hand = request.path_params.get("hand", "")
        if hand == "runner":
            return _serve_file(os.path.join(_REPO, "runner", ".gen", "release",
                                            "runner.tar.gz"), "application/gzip")
        # The observation probe is a component, not a hand: it is served by the
        # same two routes because the install mechanism is identical, and it is
        # named separately because nothing about it is a place work executes.
        if hand == "activity":
            return _serve_file(os.path.join(_bundles_dir(), "activity.tar.gz"),
                               "application/gzip")
        if hand not in _HANDS:
            return PlainTextResponse("unknown hand\n", status_code=404)
        return _serve_file(os.path.join(_bundles_dir(), f"{_HANDS[hand]}.tar.gz"), "application/gzip")

    @mcp.custom_route("/bundle/{hand}/manifest", methods=["GET"])
    async def _manifest(request):  # noqa: ANN001
        hand = request.path_params.get("hand", "")
        if hand == "runner":
            return _serve_file(os.path.join(_REPO, "runner", ".gen", "release",
                                            "runner.manifest.json"), "application/json")
        if hand == "activity":
            return _serve_file(os.path.join(_bundles_dir(), "activity.manifest.json"),
                               "application/json")
        if hand not in _HANDS:
            return PlainTextResponse("unknown hand\n", status_code=404)
        return _serve_file(os.path.join(_bundles_dir(), f"{_HANDS[hand]}.manifest.json"), "application/json")

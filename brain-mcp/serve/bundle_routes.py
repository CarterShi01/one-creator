"""brain-mcp/serve/bundle_routes.py — ADR 0055 §2 分发端点(brain-mcp 只读 GET 路由)。

生产端点(创始人 2026-07-02 拍):手↔脑既有信任线、零新组件;tailnet 私域;bundle secret-free(build 时扫)。
手侧 `oc` 从这里拉装备(worker 面 :8930 默认);同机 founder 走 fast-path 免 HTTP。

  GET /oc                     → oc 客户端脚本(`curl http://<脑>/oc | sh` 上手第一步)
  GET /bundle/<hand>          → <hand>.tar.gz(oc join/sync 拉取;build_bundle.py 预生成)
  GET /bundle/<hand>/manifest → <hand>.manifest.json(sync 判 no-op)

只读 GET;hand 白名单防路径穿越;文件缺(bundle 未 build)→ 404,不泄内部路径。
"""
import os

from starlette.responses import PlainTextResponse, Response

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))   # brain-mcp/serve → brain-mcp → repo
_HANDS = {"cc", "codex"}                          # 白名单:只发已知手,杜绝 ../ 穿越


def _team_dir():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_TEAM_DIR", os.path.join(_REPO, "team"))))


def _bundles_dir():
    return os.path.join(_team_dir(), ".gen", "bundles")


def _serve_file(path, media_type):
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return Response(f.read(), media_type=media_type)
    return PlainTextResponse("not found\n", status_code=404)


def register(mcp):
    """把三条只读路由挂到 FastMCP 的底层 HTTP app。所有面(worker/座舱)都发(bundle 无密)。"""

    @mcp.custom_route("/oc", methods=["GET"])
    async def _oc(request):  # noqa: ANN001
        return _serve_file(os.path.join(_team_dir(), "materialize", "client", "oc"),
                           "text/x-shellscript")

    @mcp.custom_route("/bundle/{hand}", methods=["GET"])
    async def _bundle(request):  # noqa: ANN001
        hand = request.path_params.get("hand", "")
        if hand not in _HANDS:
            return PlainTextResponse("unknown hand\n", status_code=404)
        return _serve_file(os.path.join(_bundles_dir(), f"{hand}.tar.gz"), "application/gzip")

    @mcp.custom_route("/bundle/{hand}/manifest", methods=["GET"])
    async def _manifest(request):  # noqa: ANN001
        hand = request.path_params.get("hand", "")
        if hand not in _HANDS:
            return PlainTextResponse("unknown hand\n", status_code=404)
        return _serve_file(os.path.join(_bundles_dir(), f"{hand}.manifest.json"), "application/json")

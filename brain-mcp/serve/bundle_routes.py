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
        # 动态烙印自身来源(修 i1-i5 的根):客户端 POSIX 前导据 __OC_SRC_URL__ 自装到
        # ~/.local/bin,并从该 URL 反推 OC_BRAIN/OC_TS_IP 默认值 → `curl <脑>/oc | sh` 一行即装。
        path = os.path.join(_team_dir(), "materialize", "client", "oc")
        if not os.path.isfile(path):
            return PlainTextResponse("not found\n", status_code=404)
        with open(path, "rb") as f:
            body = f.read()
        # 全量替换:客户端所有占位处(自装 _src、_brain_base 烙印回退)统一烙成本次请求 URL;
        # 客户端判"烙没烙"看 http 前缀,不做字面量比对,故多处替换安全。
        body = body.replace(b"__OC_SRC_URL__", str(request.url).encode())
        return Response(body, media_type="text/x-shellscript")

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

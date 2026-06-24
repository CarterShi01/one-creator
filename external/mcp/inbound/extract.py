"""inbound · extract —— 入站素材抽取分流(ADR 0042 Phase 2,飞书分享 → 统一文本)。

消费者落卡前调本模块:把飞书分享的多形态素材统一抽成文本(source_text),DAG 仍只吃文本。
分流(按输入类型 × 平台):
  · 截图(image)        → VLM(OC 路由视觉模型)OCR+理解 → 文本  【视频号/小红书截图主力】
  · 公众号/文章链接      → chubbyskills wechat-article-ingest / 正文抽取 → markdown
  · 抖音/小红书/B站链接  → chubbyskills 转写 skill(口播 ASR)→ 文本   【Phase 2,需 ASR 后端】
  · 纯文字/其他          → 原样                                      【视频号文字分享/临时】

零模型部分纯 stdlib;VLM/ASR 经 OC 路由(cli-proxy-api,计量 API 通道、非订阅,合规)。
chubbyskills(MIT,Hermes 兼容)= 内容抽取引擎,本模块只**调它的脚本**(子进程),不吸收。
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

LLM_BASE = os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://cli-proxy-api:8317").rstrip("/")
LLM_KEY = os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")
VLM_MODEL = os.environ.get("OC_VLM_MODEL", "brain-model")   # claude-sonnet-4-6:视觉 + 中文强
# chubbyskills 仓库路径(submodule;消费者容器挂入)。MIT,Hermes 兼容,内容抽取引擎。
SKILLS_DIR = os.environ.get("OC_SKILLS_DIR", os.path.join(HERE, "skills", "chubbyskills"))

# 防幻觉 prompt(研究坐实:VLM OCR 在长截图上会编造 → 明令只转写可见、不清标记、不脑补)。
_VLM_PROMPT = (
    "你是 OCR + 内容理解助手。把这张图片里的文字**逐字**转写出来,再用一两句概括图中关键信息"
    "(标题/数据/画面要点)。**铁律:只转写真实可见的内容;看不清的标 [不清];绝不编造、不脑补、"
    "不补全。** 用中文输出纯文本,不要加任何解释性前缀。"
)


# ── 截图 → VLM ────────────────────────────────────────────────────────────────
def vlm_image_to_text(image_bytes, *, mime="image/png", timeout=150):
    """一张图 → VLM OCR+理解文本。经 OC 路由(OpenAI 兼容 vision)。"""
    b64 = base64.b64encode(image_bytes).decode()
    payload = {
        "model": VLM_MODEL,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": _VLM_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}],
        "max_tokens": 1500,
        "temperature": 0,
    }
    req = urllib.request.Request(
        LLM_BASE + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + LLM_KEY},
        method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8"))
    return ((d.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "").strip()


def _mime_of(path):
    p = path.lower()
    if p.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if p.endswith(".webp"):
        return "image/webp"
    if p.endswith(".gif"):
        return "image/gif"
    return "image/png"


# ── 文章正文抽取(公众号/网页)────────────────────────────────────────────────
def article_to_text(url, *, timeout=60):
    """公众号/网页文章 → 正文文本(**可选预取**)。trafilatura(纯 HTTP,公众号成熟)装了就用;
    没装 / 抓不到 → 返回空,上层透传 source_url,交回 workflow read 步用 web 工具直接读(原设计)。
    (chubbyskills wechat-article-ingest 是写文件式、非 stdout,不在此处用;它的价值在视频转写 Phase 2。)"""
    try:
        import trafilatura  # 可选依赖;装了 = watcher 端预取正文(更稳,绕 read 步可能的 CAPTCHA)
        downloaded = trafilatura.fetch_url(url)
        if downloaded:
            txt = trafilatura.extract(downloaded, include_comments=False)
            if txt:
                return txt.strip()
    except Exception:
        pass
    return ""


_WX_ARTICLE = re.compile(r"https?://mp\.weixin\.qq\.com/", re.I)
_DOUYIN = re.compile(r"https?://(v\.douyin\.com|www\.douyin\.com|www\.iesdouyin\.com)/", re.I)
_SHORTVIDEO = re.compile(r"https?://[^\s]*(douyin\.com|xiaohongshu\.com|xhslink\.com|bilibili\.com|b23\.tv)", re.I)

# 云 ASR 视频口播转写(B 决策:用云 ASR,key 由创始人配)。env 驱动,零 key 则不转写、降级。
#   OC_TRANSCRIBE_CMD = 一个命令:收 <视频URL> 参数,stdout 出转写文本(创始人按自己的云 ASR 写,带 key)。
#     例:OC_TRANSCRIBE_CMD="/one-creator/external/mcp/inbound/asr/transcribe.sh"(模板见 asr/,填通义/火山 key)。
#   没配 OC_TRANSCRIBE_CMD → transcribe_video 返回空 → 上层降级(抖音用文案 / 透传链接给 read 步)。
OC_TRANSCRIBE_CMD = os.environ.get("OC_TRANSCRIBE_CMD", "")


def transcribe_video(url, *, timeout=600):
    """短视频链接 → 口播转写文本(经创始人配的云 ASR 命令)。未配则返回空(降级)。
    脏活(解析直链 → 云 ASR)封装在 OC_TRANSCRIBE_CMD 里;本函数只做调度,不绑死某家 ASR。"""
    if not OC_TRANSCRIBE_CMD:
        return ""
    try:
        r = subprocess.run(OC_TRANSCRIBE_CMD.split() + [url],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return ""
_MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
              "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def douyin_caption(url, *, timeout=20):
    """抖音链接 → 文案/标题(desc),**无需 ASR、无需下载视频**:解析分享页 _ROUTER_DATA。
    脆(研究坐实:抖音风控会变即坏)→ 失败返回空,交回上层透传链接给 read 步。口播转写 = Phase 2b(ASR)。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _MOBILE_UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            html = r.read().decode("utf-8", "ignore")
        m = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", html, re.DOTALL)
        if not m:
            return ""
        data = json.loads(m.group(1))
        # 在 loaderData 里找带 desc 的 item(抖音页面结构会变,做宽松搜索)
        def _find_desc(o):
            if isinstance(o, dict):
                d = o.get("desc")
                if isinstance(d, str) and d.strip():
                    return d.strip()
                for v in o.values():
                    r = _find_desc(v)
                    if r:
                        return r
            elif isinstance(o, list):
                for v in o:
                    r = _find_desc(v)
                    if r:
                        return r
            return ""
        return _find_desc(data)
    except Exception:
        return ""


# ── 分流入口 ──────────────────────────────────────────────────────────────────
def enrich(item, inbox_dir):
    """item(inbox JSON)→ {source_text, source_kind}。消费者落卡前调用。
    item 约定附加字段(连接器②插件写):image_files=[相对 inbox 的图片文件名], image_ids=[飞书 image_key]。"""
    text = (item.get("text") or "").strip()
    links = item.get("links") or []

    # 1) 截图优先(视频号/小红书截图主力):本地图片文件 → VLM
    parts = []
    for rel in (item.get("image_files") or []):
        path = os.path.join(inbox_dir, rel)
        try:
            with open(path, "rb") as f:
                parts.append(vlm_image_to_text(f.read(), mime=_mime_of(path)))
        except Exception as e:
            parts.append(f"[图片抽取失败 {rel}: {e}]")
    if parts:
        merged = "\n\n".join(([text] if text else []) + parts).strip()
        return {"source_text": merged, "source_kind": "screenshot"}

    # 2) 公众号/文章链接 → 正文
    url = links[0] if links else ""
    if url and _WX_ARTICLE.search(url):
        body = article_to_text(url)
        if body:
            merged = "\n\n".join(([text] if text else []) + [body]).strip()
            return {"source_text": merged, "source_kind": "article"}

    # 3) 短视频链接(抖音/小红书/B站)→ 口播转写优先(云 ASR,若配),降级抖音文案 / 透传
    if url and _SHORTVIDEO.search(url):
        tr = transcribe_video(url)   # 配了 OC_TRANSCRIBE_CMD(云 ASR)才出口播
        if tr:
            merged = "\n\n".join(([text] if text else []) + [f"【口播转写】{tr}"]).strip()
            return {"source_text": merged, "source_kind": "transcribe"}
        if _DOUYIN.search(url):       # 没转写 → 抖音退而求文案(desc,无需 ASR)
            cap = douyin_caption(url)
            if cap:
                merged = "\n\n".join(([text] if text else []) + [f"【抖音文案】{cap}"]).strip()
                return {"source_text": merged, "source_kind": "douyin_caption"}
        # 都没拿到 → 透传链接 + 转发文本给 read 步初判(标注口播未转写)

    # 4) 纯文字/其他 → 原样(视频号文字分享 / 临时一次性)
    return {"source_text": text, "source_kind": "text"}


if __name__ == "__main__":
    # CLI(信息交互官内容素材分支调用,ADR-0044):抽取统一文本 → 打印 JSON {source_text, source_kind}。
    #   extract.py --url <链接>       抖音/公众号/文章/短视频 → 文案/正文/转写
    #   extract.py --image <截图路径>   截图 → VLM OCR
    #   extract.py --text "<纯文本>"    原样
    import argparse
    import json as _json
    ap = argparse.ArgumentParser(description="OC 内容抽取:链接/截图/文本 → 统一文本 JSON")
    ap.add_argument("--url", default="", help="内容链接(抖音/公众号/文章/短视频)")
    ap.add_argument("--image", default="", help="截图路径(VLM OCR)")
    ap.add_argument("--text", default="", help="纯文本(原样)")
    a = ap.parse_args()
    if a.image and os.path.isfile(a.image):
        item = {"image_files": [os.path.basename(a.image)], "text": a.text}
        out = enrich(item, os.path.dirname(os.path.abspath(a.image)))
    elif a.url:
        out = enrich({"text": a.text, "links": [a.url]}, "")
    elif a.text:
        out = {"source_text": a.text, "source_kind": "text"}
    else:
        ap.print_help(); sys.exit(1)
    print(_json.dumps(out, ensure_ascii=False))

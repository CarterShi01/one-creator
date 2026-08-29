"""Local/network material-extraction adapter for ContentIngress.

Consumers call this before creating a card, because the DAG only ever eats text.
Routing by input type and platform:
  · screenshot     VLM OCR and understanding -> text
  · article link   body extraction -> markdown
  · video link     spoken-word ASR transcription -> text
  · plain text     passed through unchanged

The model-free paths are pure stdlib. VLM and ASR go through the OC router on a
metered API channel rather than a subscription. The content-extraction engine is
called as a subprocess and never absorbed into this repo.
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))

LLM_BASE = os.environ.get("OC_LLM_BASE_URL", "http://cli-proxy-api:8317").rstrip("/")
LLM_KEY = os.environ.get("OC_LLM_API_KEY", "local-router-key")
VLM_MODEL = os.environ.get("OC_VLM_MODEL", "brain-model")   # vision-capable, strong in Chinese
# Third-party extraction source, pinned outside the application package.
DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[4] / "oc_app/modules/content_ingress/providers/chubbyskills/upstream"
SKILLS_DIR = os.environ.get("OC_SKILLS_DIR", str(DEFAULT_SKILLS_DIR))

# Anti-hallucination prompt: VLM OCR invents text on long screenshots, so it is
# told to transcribe only what is visible and mark anything unclear.
_VLM_PROMPT = (
    "你是 OCR + 内容理解助手。把这张图片里的文字**逐字**转写出来,再用一两句概括图中关键信息"
    "(标题/数据/画面要点)。**铁律:只转写真实可见的内容;看不清的标 [不清];绝不编造、不脑补、"
    "不补全。** 用中文输出纯文本,不要加任何解释性前缀。"
)


# ── Screenshot to VLM ───────────────────────────────────────────────────────
def vlm_image_to_text(image_bytes, *, mime="image/png", timeout=150):
    """One image to OCR-plus-understanding text, through the OC router's vision API."""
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


# ── Article body extraction ─────────────────────────────────────────────────
def article_to_text(url, *, timeout=60):
    """Article to body text, as an optional prefetch. Uses trafilatura when it is
    installed; otherwise returns empty and the caller passes source_url through
    for the workflow's read step to fetch with a web tool."""
    try:
        import trafilatura  # optional: prefetching here avoids a CAPTCHA in the read step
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

# Cloud ASR transcription, driven entirely by env so no vendor is hard-wired.
#   OC_TRANSCRIBE_CMD takes a video URL and prints the transcript on stdout;
#   see asr/ for a template. Unset means transcribe_video returns empty and the
#   caller degrades to the post's own caption or passes the link through.
OC_TRANSCRIBE_CMD = os.environ.get("OC_TRANSCRIBE_CMD", "")


def transcribe_video(url, *, timeout=600):
    """Short-video link to transcript text, via the configured cloud ASR command.

    Returns empty when unconfigured. Resolving the direct URL and calling ASR are
    both inside OC_TRANSCRIBE_CMD, so no single vendor is baked in here."""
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
    """Short-video link to its caption, with no ASR and no download, by parsing the
    share page's embedded router data.

    Fragile by nature: the platform changes this and it breaks. Failure returns
    empty so the caller passes the link through to the read step."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _MOBILE_UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            html = r.read().decode("utf-8", "ignore")
        m = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", html, re.DOTALL)
        if not m:
            return ""
        data = json.loads(m.group(1))
        # Search loosely for an item carrying desc: the page structure changes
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


# ── Routing entry point ─────────────────────────────────────────────────────
def enrich(item, inbox_dir):
    """An inbox item to {source_text, source_kind}, called before a card is created.

    Connectors may add image_files (names relative to the inbox) and image_ids."""
    text = (item.get("text") or "").strip()
    links = item.get("links") or []

    # 1) Screenshots first: a local image file goes to the VLM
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

    # 2) Article links: extract the body
    url = links[0] if links else ""
    if url and _WX_ARTICLE.search(url):
        body = article_to_text(url)
        if body:
            merged = "\n\n".join(([text] if text else []) + [body]).strip()
            return {"source_text": merged, "source_kind": "article"}

    # 3) Short-video links: prefer transcription, fall back to the caption
    if url and _SHORTVIDEO.search(url):
        tr = transcribe_video(url)   # only produces text when ASR is configured
        if tr:
            merged = "\n\n".join(([text] if text else []) + [f"【口播转写】{tr}"]).strip()
            return {"source_text": merged, "source_kind": "transcribe"}
        if _DOUYIN.search(url):       # no transcript: fall back to the caption
            cap = douyin_caption(url)
            if cap:
                merged = "\n\n".join(([text] if text else []) + [f"【抖音文案】{cap}"]).strip()
                return {"source_text": merged, "source_kind": "douyin_caption"}
        # Nothing worked: pass the link and forwarded text to the read step

    # 4) Plain text and everything else: unchanged
    return {"source_text": text, "source_kind": "text"}


if __name__ == "__main__":
    # CLI: extract unified text and print JSON {source_text, source_kind}.
    #   extract.py --url <link>      video, article, or post -> caption/body/transcript
    #   extract.py --image <path>    screenshot -> VLM OCR
    #   extract.py --text "<text>"   unchanged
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


class MaterialExtractorAdapter:
    def enrich(self, item: dict[str, object], inbox_dir: str) -> dict[str, str]:
        return enrich(item, inbox_dir)


__all__ = ["MaterialExtractorAdapter", "enrich"]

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
# chubbyskills 仓库路径(submodule/clone;消费者容器挂入)。缺省 = 与本仓同级 vendor 位。
SKILLS_DIR = os.environ.get("OC_SKILLS_DIR", os.path.join(HERE, "skills"))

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
    """公众号/网页文章 → 正文文本。优先 chubbyskills wechat-article-ingest 脚本;
    回退 trafilatura(纯 HTTP,公众号成熟);都不可用则空(交回上层兜底)。"""
    script = os.path.join(SKILLS_DIR, "wechat-article-ingest", "scripts", "fetch_article.py")
    if os.path.isfile(script):
        try:
            r = subprocess.run([sys.executable, script, url], capture_output=True, text=True, timeout=timeout)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    try:
        import trafilatura  # 可选依赖;装了就用
        downloaded = trafilatura.fetch_url(url)
        if downloaded:
            txt = trafilatura.extract(downloaded, include_comments=False)
            if txt:
                return txt.strip()
    except Exception:
        pass
    return ""


_WX_ARTICLE = re.compile(r"https?://mp\.weixin\.qq\.com/", re.I)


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

    # 3) 抖音/小红书/B站等短视频链接 → Phase 2(转写 skill,需 ASR);暂原样透传文本+链接
    #    (分析步 read 仍能据标题/分享文案 + 链接做初判;接 ASR 后这里补口播转写)

    # 4) 纯文字/其他 → 原样(视频号文字分享 / 临时一次性)
    return {"source_text": text, "source_kind": "text"}


if __name__ == "__main__":
    # 手测:extract.py <图片路径>  → 打印 VLM 文本
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        with open(sys.argv[1], "rb") as f:
            print(vlm_image_to_text(f.read(), mime=_mime_of(sys.argv[1])))
    else:
        print("用法:extract.py <图片路径>(测 VLM);或作模块被消费者 import 调 enrich()")

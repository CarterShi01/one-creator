---
doc: design
title: "内容情报流水线 — 原始case · extract · oc-content-intel · 三入口 · 视频分析"
canon_ref: info-interaction
status: current
adrs: ["0044"]
last_reconciled: "2026-08-08"
---

# 内容情报流水线(oc-content-intel)

> 子章,母章见 [`info-interaction.md`](info-interaction.md)。
> **OC 的"第一要务" case**:刷到外部好内容 → 转发进飞书 → 大脑甄别 → 读/分析 → 产出「OC 可借鉴评估报告」→ 存 notebook + 回飞书。

## 1. 原始 case(全自动闭环,已验证)

```
刷到好内容 →(链接 / 截图 / @元宝豆包总结后复制文字)→ 转发进飞书 @OrgBot
  → 信息交互官甄别为内容素材 → 走 oc-content-intel 评估流程
  → 产出带「借鉴价值评分 + 落地建议」的评估报告 → 回飞书群 + 落 notebook
```
2026-06-23 真飞书测:发"记忆分层"文字 → 产出完整评估报告(评分表 + 落地形态,且读了 OC 真实状态 memory 91%/reflux),成功。

## 2. 抽取层 `external/mcp/inbound/extract.py`

把各类素材统一成文本。四个抽取器 + CLI(信息交互官调):

| 入口 | 函数 | 产出 source_kind | 依赖 |
|---|---|---|---|
| 截图 | `vlm_image_to_text` | screenshot | OC 路由 `cli-proxy-api:8317` 的 `brain-model`(claude-sonnet-4-6 视觉) |
| 公众号(mp.weixin) | `article_to_text` | article | trafilatura(已烤进卷) |
| 抖音短链 | `douyin_caption` | douyin_caption | `_ROUTER_DATA` 解析(无需 ASR) |
| 短视频口播 | `transcribe_video` | transcribe | yt-dlp(stage①)+ `OC_TRANSCRIBE_CMD` 云 ASR(stage②,待配) |
| 其它链接/纯文字 | —(透传) | text/article | 非公众号文章透传 URL 给 workflow 的 read 步用 web 读 |

CLI:`extract.py --url <链接> | --image <截图> | --text "<文本>"` → JSON `{source_text, source_kind}`。

## 3. 分析流 `workflows/oc-content-intel.yaml`

DAG:`read(researcher) → analyze(researcher) → evolve(researcher)`。
- inputs:`source_url / source_text / source_kind / slug`。
- 产出:「OC 可借鉴评估报告」→ notebook(`/notebook/knowledge/oc-content-intel/`,可搜索)→ `lark_notify` 推飞书。
- 信息交互官创建 WorkItem/root graph:`workflow.py instantiate oc-content-intel.yaml --project-ref project://one-creator --set source_url=.. source_text=.. source_kind=.. slug=..`,然后回"已受理,报告稍后"(报告由 Backlog Cards 按 Role/Hand 异步产出,不在本轮等)。

## 4. 三条内容入口(创始人工作流)

| 内容类型 | 创始人操作 | OC 侧 | 状态 |
|---|---|---|---|
| 公众号/文章 | 转发链接 | trafilatura 预取 / workflow read 步读 → 评估报告 | ✅ |
| 截图(视频号/任意) | 发截图 | VLM OCR → 评估报告 | ✅ |
| 视频(视频号/抖音) | **App 内 @元宝/@豆包 让平台 AI 总结 → 复制文字粘给 OC** | 文字 → 评估报告 | ✅ |

## 5. 视频解析 — 为什么走"@元宝/@豆包 粘贴"(创始人决策)

**全自动抓视频转写有两堵墙,不值得为当前用量硬闯:**
1. **容器网络抓不到抖音视频**(实测:hermes-agent 容器访问外部视频平台被阻断)。
2. 云 ASR 需 key + 要可公网访问的音频 URL。

**云 ASR 比价(若以后做):** 用量极低 → 三家免费额度全覆盖,基本免费。付费单价:火山 0.8 元/h(最便宜)· 通义听悟 ~0.6 元/h(免费额度最壕,公测 100h)· 讯飞不透明。**价格非瓶颈,抓视频才是。**

**最优路 = App 内 @元宝/@豆包 总结 → 复制文字:**
- 白嫖**平台自己的视频访问权**(API 给不了:豆包/混元"视频理解"API 要先上传视频=回到抓视频墙;`yuanbao-free-api` 非官方有封号风险)。
- 零成本、零封号、零工程,正好落进"截图+文字"路。
→ **结论:不接视频 API、不接 ASR、不碰抓视频墙;视频用 @AI 总结粘贴。** 信息交互官 SOUL 已认"粘贴的视频总结 = 内容素材"。

## 6. 运行态依赖(持久化坑)

- `/opt/hermes` 是**挂载卷**(`hermes-agent-src`),镜像里 pip 装的被卷遮蔽 → 运行时依赖须**装进卷**(`docker exec ... uv pip install`)才持久;Dockerfile 的 RUN 是卷重建时的兜底。
- 已装(卷):`lark-oapi`(原生飞书)· `trafilatura`(公众号正文)· `yt-dlp`(视频 stage①;ffmpeg base 已有)。
- `external/mcp/inbound` 经 compose 挂进 `/one-creator/external/mcp/inbound`(只挂 inbound,**不挂 external/router** 真实 key)。

## 7. 历史(自缝管线退役中:意图已定、存量未清)

ADR-0042/0043 的自缝入站(LangBot→inbox→watcher→consumer→router→落卡)是**不知道原生飞书 adapter 存在而重造**,退役意图已定(见 ADR-0044),但**存量未清**:`external/mcp/inbound/` 里 `router.py`/`selftest_router.py`/`policy.example.yaml` 及 README 中 `recall_inbound` 表述仍在,待出清。保留 `extract.py`+`asr`+`skills`(内容抽取)。入站改走原生 `handle_message` → 信息交互官。

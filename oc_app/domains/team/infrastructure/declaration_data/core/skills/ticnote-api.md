---
name: ticnote-api
description: |
  TicNote(出门问问)AI 会议记录硬件配套知识库的 API 集成:AppKey 认证、查项目/文件列表、
  读转写稿与 AI 总结、翻译/分享/播客/Deep Research、上传新文件到知识库。
  Triggers:
  - "ticnote", "TicNote"
  - "会议记录", "会议纪要", "查会议", "查一下会议"
  - "ticnote 知识库", "上传到 ticnote"
version: 1.0.0
platforms: [linux, macos, windows]
prerequisites:
  env_vars: [TICNOTE_APPKEY]
metadata:
  hermes:
    tags: [ticnote, meeting-notes, productivity, api]
  provenance:
    via: manual
---

# TicNote API

TicNote 硬件录音笔配套云知识库的 REST API。用户已在 TicNote App/Cloud 里生成会议转写与
AI 总结,本 skill 让 Hermes 能直接查到这些文档,不用用户手动打开 App 翻找。

## 认证

### 0. 获取 AppKey(一次性,人工操作)

用户登录 TicNote 平台(国内 `https://www.ticnote.cn` / 海外 `https://www.ticnote.com`)→
右上角头像→账户设置→API 密钥→新建密钥,复制形如 `tncn_sk_...` / `tnovs_sk_...` 的字符串
(仅显示一次)。存入 `$HERMES_HOME/.env`(等价 `~/.hermes/.env`,两容器共挂载):

```
TICNOTE_APPKEY=tncn_sk_xxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 1. AppKey 前缀 → Base URL

| AppKey 前缀 | 环境 | Base URL |
|---|---|---|
| `tncn_sk_` | 国内正式 | `https://voice-api.ticnote.cn` |
| `tncn_sit_sk_` | 国内测试 | `https://voice-api-sit.ticnote.cn` |
| `tnovs_sk_` | 海外正式 | `https://ainote-api.mobvoi.com` |
| `tnovs_sit_sk_` | 海外测试 | `https://ainote-sit-api.mobvoi.com` |

### 2. 用 AppKey 换 Token(每次会话开头先做一次,有效期 24 小时)

```bash
curl -sX POST "<BASE_URL>/api/p1/appkey/login" \
  -H "Content-Type: application/json" \
  -d "{\"appkey\": \"$TICNOTE_APPKEY\"}"
# → {"code":0,"data":{"token":"eyJ...","tokenType":"Bearer"}}
```

后续所有请求带 `Authorization: Bearer <token>`。`code` 非 0 时把 `msg` 原样反馈用户(常见
11865=AppKey 不存在/拼写错、11864/11866=账号问题),不要静默重试。

## 查文档(核心工作流)

### 3. 查知识库项目/文件夹列表

```bash
curl -sX GET "<BASE_URL>/api/v2/file-index/chats?query=<可选关键词>" \
  -H "Authorization: Bearer <TOKEN>"
```
返回 `chats[]`,每项含 `project_id`、`project_name`、`projectInfo.fileNum`。对用户只展示
**名称 + 文件数**,不展示内部 id。

### 4. 查项目下文件列表

```bash
curl -sX GET "<BASE_URL>/api/v1/file-index/file-tree?rootId=<PROJECT_ID>" \
  -H "Authorization: Bearer <TOKEN>"
```
返回 `fileTree[]`(树形),每个文件节点含 `id`(=recordId,查详情用)、`name`、`fileType`。
对用户只展示**序号 + 名称**。

### 5. 读文件详情(转写稿 / AI 总结)

```bash
curl -sX GET "<BASE_URL>/api/v2/file-index/file-detail/<RECORD_ID>" \
  -H "Authorization: Bearer <TOKEN>"
```
音视频文件返回 `transcribeJson`(转写全文)+ `summaryJson`(AI 总结);文档类文件返回
`transcribeJson`(预览内容)。`status` 状态码:-1 录音中/0 待处理/1 处理中/2 已完成/
3 失败/4 转录成功/5 总结成功。用户问"查某会议"时,流程 = 3 查项目 →(用户选项目或按名称
模糊匹配)4 查该项目文件 →(按文件名匹配)5 取详情,把 `summaryJson`(优先)或
`transcribeJson` 内容整理成人话回答,不要甩原始 JSON 给用户。

## 其他能力(按需触发,非查文档主流程)

| 需求 | 接口 |
|---|---|
| 上传新文件到知识库(三步:签名→PUT 到 COS→注册) | `GET /api/v1/tencent/oss/apply/token` → `PUT {cos_url}` → `POST /api/v1/knowledge/upload` |
| 提交转写任务(自动转写关闭时手动触发) | `POST /api/v1/task/transcribe/commit` |
| 重新总结(音频) | `POST /api/v1/task/resummary/commit` |
| 文件总结(非音频文档) | `POST /api/project/project/summary/local_file?taskId=<fileId>` |
| 翻译已有转写内容 | `POST /api/v1/translate` `{transcribeId, targetLanguage}` |
| 生成分享链接 / 访问分享 | `POST /api/share/{audio|localFile}` / `GET /api/share/{type}/{code}` |
| 生成播客音频 | `POST /api/podcast/generate` `{summaryId}` 或 `{localFileId}` |
| Deep Research(基于文件内容深度提问) | `POST /api/v1/deep/research/query`,`sessionId` 取自 file-detail 的 `dprSessionId` |
| 用户设置(自动转写开关等) | `GET/PUT /api/v1/user/setting` |
| 知识库文件管理(删/改名/复制/移动) | `POST /api/v1/knowledge/delete/batch` · `PUT /api/v1/knowledge/edit/{recordId}` · `POST /api/v1/knowledge/copyTo/{targetParentId}` · `POST /api/v1/knowledge/moveTo/{targetParentId}` |

这些接口的完整请求/响应字段与错误码,参见上游官方 skill 包
(`https://ticnote.com/zh/skill` → `ticnote-api.zip`)。上传/管理类操作涉及用户知识库内容
变更,执行前先跟用户确认目标项目和意图,不要静默操作。

## 错误处理

| HTTP 状态码 | 处理 |
|---|---|
| 401 | Token 过期,重新走第 2 步换 Token |
| 403 | AppKey 权限不足,提示用户检查密钥权限范围 |
| 429 | 频率超限,退避重试 |

业务层 `code: 503`(HTTP 200 内)= 无权限写入目标项目(AppKey 对应账号非该项目 owner),
提示用户换目标项目或换 owner 的 AppKey。

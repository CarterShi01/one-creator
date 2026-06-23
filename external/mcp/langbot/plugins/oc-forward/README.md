# oc-forward — OC 入站感知哑管(LangBot 插件)

ADR 0042 入站感知层的「哑管」。把飞书群里**转发进来的素材**(视频号/抖音/公众号链接)写进 OC inbox 目录,
并 `prevent_default()` 抑制 LLM 回复。**零 LLM、零 token** —— 真正的「读取→甄别→可借鉴评估」由脑侧 workflow 做。

## 它做什么(只做这点)
- 监听 `GroupMessageReceived`(+ 可选 `PersonMessageReceived`)。
- 抽消息文本 + 链接;按 `group_id` 过滤到目标群(MongoAI 群);空/过短且无链接则跳过。
- 原子写一个 JSON 到 `inbox_dir`(默认 `/one-creator-inbox`,= 与脑容器共享的卷):
  `{"msg_id","text","sender","chat_id","is_group","links":[...],"ts"}`,文件名 `<msg_id>.json`(去重)。
- `event_context.prevent_default()` —— 不回话,不进 LLM。

## 它不做什么(哑管纪律,ADR 0042)
- 不调 LLM、不当 agent、不落卡。落卡=脑侧 `oc_inbox_consume.py`(**事件驱动 --watch/inotify**,非 cron)消费 inbox → `workflow.py instantiate oc-content-intel.yaml`。
- 不开 LangBot 的 box 沙箱/pipeline LLM。

## 配置(LangBot WebUI → 插件配置)
| 项 | 默认 | 说明 |
|---|---|---|
| `inbox_dir` | `/one-creator-inbox` | 落盘共享目录(也可用 env `OC_LARK_INBOX`) |
| `group_id` | `''` | 只收该飞书群 chat_id(MongoAI 群=`oc_e40b25ffbbf3095c54c91dd5af20c4c7`);空=所有群 |
| `min_text_length` | 4 | 无链接且短于此则跳过 |
| `enable_private` | false | 私聊也转发 |

## 装法
LangBot 插件目录挂 / 复制本目录,WebUI 启用并填配置;或 `lbp` CLI 安装。bot 的 pipeline 不绑 LLM。
真相源:[`../../README.md`](../../README.md) · ADR 0042。

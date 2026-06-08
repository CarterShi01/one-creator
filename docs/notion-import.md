# 从 Notion 导入笔记 —— Hermes 脑遥控(MCP 那条腿)

把 Notion 笔记拉进个人 notebook 库(plain-md vault),走 one-creator 的 MCP glue:
Hermes 挂 Notion MCP → 脑读你的页 → 写进 `notebook/` → 可选 `wiki-ingest` 喂 fold。
**全程脑遥控,不碰 Mac。** 决策见 deep-research 那次的导入对比(下方"何时仍用 Obsidian Importer")。

## 已接(2026-06-08)

`hermes-home/config.yaml` 的 `mcp_servers:` 加了 `notion`(镜像 lark 形态):
```yaml
  notion:
    command: "npx"
    args: ["-y", "@notionhq/notion-mcp-server"]   # 官方 Notion MCP,API 2025-09-03
    env:
      NOTION_TOKEN: "${NOTION_TOKEN}"               # 从 hermes-home/.env 展开
    connect_timeout: 120
    timeout: 120
```
`hermes-home/.env` 已加 `NOTION_TOKEN=` 占位(gitignored,不泄)。

## 你的一次性设置(我替不了,涉及你 Notion 账号)

1. **建 integration**:notion.so/my-integrations → New internal integration → 拿 token `ntn_...`。
2. **填 token**:`hermes-home/.env` 里 `NOTION_TOKEN=ntn_...`。
3. **共享页面**:在 Notion 里,把要导的页面/数据库 `•••` → Connections → 加上你这个 integration。
   ⚠️ Notion 权限模型:**integration 只能看你显式共享的**;没共享 = 读不到。
4. **reload MCP**:改了 `mcp_servers` 后 Hermes 会提示 reload(`mcp_reload_confirm: true`),确认即可;或在 webui/CLI 触发。连上后脑就有 `mcp_notion_*` 工具。
   (token 为空时 notion server 会起但 API 401 —— 无害,填了 token reload 一次即通。)

## 导入 brief(连上后,在 webui 跑这段)

> 用 notion 工具,把以下页面导入个人 notebook:
> 【贴页面标题/URL,<20 个】
>
> 对每页:① 读全文(含子块);② 忠实转成 Markdown(标题/列表/callout/toggle/代码/表格);
> ③ 写到 `hermes-home/notebook/imported-notion/<kebab-标题>.md`,frontmatter 带
> `title / notion_id / source_url / created`;④ 内部 Notion 链接 → `[[wikilink]]`
> (先建 notion-id→文件名 映射,再回填);⑤ 图片下载到 `imported-notion/_assets/`,链接改本地相对路径;
> ⑥ 末尾打印一张 manifest(导了哪些、链到哪、有无丢图)。
> 完成后**先别 wiki-ingest**,等我审一遍质量再决定是否折进 wiki 喂 fold。

(增量导入复用同一段,换页面列表即可。)

## 何时仍用 Obsidian Importer(诚实边界)

- **一大坨/含数据库的初始 dump** → Obsidian Importer(Notion 导 HTML → Importer)**保真更高、更省 token**:它专治嵌套 toggle/callout、数据库、内链 ID 重映射、图片过期 URL。
- **MCP 脑遥控适合**:<20 精选页、增量、自动化、接学习回路 —— 即本文场景。
- 走 MCP 时若页面结构复杂,底层可挂 `notion-to-md` 做忠实块转换,脑只编排。

## 安全 / 可移植

- token 在 gitignored 的 `.env`,不进任何 git。
- 落地是 plain-md(不锁死);Notion 只读源,导入即与 Notion 脱钩。
- 移除集成:删 `mcp_servers.notion` 块 + 清 `.env` 的 NOTION_TOKEN 即可,零残留。

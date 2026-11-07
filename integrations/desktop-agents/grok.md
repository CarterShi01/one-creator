# Grok / Grok Bot

在 Grok 的 Custom MCP 或 Grok Bot 的 Add MCP 中填写：

```text
https://YOUR_OC_ORIGIN/mcp
```

使用 OAuth 浏览器授权；不要把 OC Account session cookie、外部应用凭据或 Grok 云电脑凭据复制到 OC。grok.com 运行在 xAI 云端，因此这个 URL 必须能从公网访问并使用稳定 HTTPS。Grok Bot 若支持本地 command 形式，也仍建议生产环境直接连接 OC 的标准 HTTPS endpoint，避免额外常驻桥接进程成为第二套身份边界。

# 接订阅档省钱:`--claude-login`

`brain-model` 默认走 Anthropic 计量 key。想用 Claude 订阅省钱,登录一次(暴露为 `claude-sub` 备用通道):

```bash
# 干净 shell(没设 ANTHROPIC_API_KEY/BASE_URL);无浏览器用 --no-browser + 已映射的 127.0.0.1:54545
docker compose exec cli-proxy-api /CLIProxyAPI/CLIProxyAPI --no-browser --claude-login
curl -s -H "Authorization: Bearer local-router-key" http://127.0.0.1:8317/v1/models   # 核对模型名
```

要让大脑改用订阅,把 `external/router/config.yaml` 里 `brain-model` 的 alias 从 `claude-api-key` 挪到订阅档
(`oauth-model-alias.claude`),再 `docker compose restart cli-proxy-api`。

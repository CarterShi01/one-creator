---
name: api-contract-fuzz
description: 当 qa 角色要验一个有 OpenAPI/GraphQL schema 的 API 实现是否符合契约、并扛得住畸形输入时,用本 skill 壳调 schemathesis 做基于 schema 的 property/模糊测试——自动从 schema 生成大量边界/畸形请求,抓 500/契约违背/未声明状态码,出可复现失败用例。qa 拥有。补 playwright(UI 流)/qa-orchestra 缺的 API 契约层:property-based 测试比手写用例发现更多缺陷(同类工具里最权威)。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [qa, api-testing, contract-testing, fuzzing, schemathesis]
---

# api-contract-fuzz

qa 的 API 契约/模糊测试:对有 OpenAPI/GraphQL schema 的服务,**自动生成**海量边界/畸形请求,抓实现与契约的背离。

> 工具 = `schemathesis`(底座二进制/`uvx schemathesis`,同类最权威,peer-reviewed 比次优 fuzzer 多抓 1.4–4.5× 缺陷)。无 MCP,壳调 CLI。

## 何时用
- 被测改动涉及一个**声明了 OpenAPI/GraphQL schema** 的 API;
- 想验"实现真的符合契约吗 + 畸形输入会不会 500/泄漏";
- 在 build-smoke 绿之后、契约面要深测时。

## 步骤
1. **拿 schema + 起服务**:确认 schema 位置(`/openapi.json` / 文件)与服务 base-url(先 [[build-smoke]] 确认起得来)。
2. **跑 schemathesis**:`schemathesis run <schema-url-or-file> --url <base-url> --checks all --report` —— `--checks all` 含:未声明状态码、响应 schema 一致性、500 server-error、header 一致性等。认证用 `--header "Authorization: ..."`(令牌走环境,别硬编码进卡)。
3. **聚焦/控量**:大 API 用 `--include-path`/`--max-examples` 控规模别跑爆;CI 模式可 `--hypothesis-seed` 固定可复现。
4. **分级失败**:每个失败给 `端点 · 触发输入(curl 可复现)· 期望 vs 实际 · 类别(契约违背/500/未声明码)`。500 与契约违背 = 真缺陷;边界歧义 = 回 architect 确认契约。
5. **出报告 + 回执**:给出"测了 N 端点 / M 失败"+ 可复现用例；有持久 WorkItem 时用 `work_signal(sig="done"|"blocked", result=...)` 回执，临时 run 就在结果里返回。**如实报**,跑不动就说降级。契约本身有歧义 → 不是实现 bug,回 architect(契约真相源)。

## 纪律
- **如实 + 可复现**:每个失败附最小可复现请求,不夸大;schemathesis 没装就明说降级。
- **测契约符合度,不改实现**:发现 bug 回作者/architect,自己不改。
- **契约歧义归 architect**:实现 vs 契约不符,先判是实现错还是契约错——契约是跨角色真相源,改契约不是 qa 的活。
- **控量防爆**:property 测试可生成海量请求,`--max-examples`/路径过滤控规模,`df -h /` 看盘。

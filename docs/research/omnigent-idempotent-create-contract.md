# Omnigent 原子幂等 Session Create 最小上游合同

> 📐 设计深挖：本文冻结固定上游版本仍缺失的“跨网络结果幂等”增强；当前系统事实仍以
> `docs/design/` 和 ADR 0122 为准，不能把本提案当作已经存在的上游能力。
>
> 状态：可用性/自动恢复增强提案，尚未进入固定上游。pre-start policy 安全已经由固定版 multipart
> Session + session-scoped Agent 原子事务满足；本文不再是该安全门禁。基线：Omnigent
> `8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e`。

## 1. 已有原子性与剩余缺口

固定版的 JSON `POST /v1/sessions` 没有幂等键，带共享 Agent/Host/initial items 的路径在 create 响应前会依次执行：

1. `create_conversation()`；
2. 写 session overrides；
3. `set_labels()`；
4. 写 creator permission；
5. 绑 Host/Runner，并可能触发 worktree、sandbox 或初始消息副作用。

Conversation store 还允许 AP conversation DB 与 Omnigent operational DB 使用不同的
SQLAlchemy transaction。因此 `labels.oc.intent` 只是恢复线索，不是与 Session row
原子的唯一键。如果 Server 已提交 Session 而 201 响应丢失，客户端无法区分
“未执行”与“已执行但响应丢失”。

OC 现有 durable send fence 已保证一个 Intent **最多 POST 一次**，但 fence 后的
`unknown` 只能 reconcile/operator 裁决；这不等于 exactly-once。

固定版同时已有 multipart bundled create：它在单一 DB transaction 内创建空 Session、session-scoped Agent、
metadata、labels 与 owner grant，并返回 `session_id/agent_id`。OC 默认自动路径使用这个合同，随后在启动 Host
和发送首消息前回读 raw bundle，因此不需要本文增强来解决共享 Agent policy race。本文只解决“HTTP 响应是否
丢失”的可用性窗口，以及未来把 at-most-once + operator reconcile 提升为自动稳定结果。

## 2. 最小公开 API

### 2.1 请求

`POST /v1/sessions` 接受可选 header：

```http
Idempotency-Key: <opaque 1..256 bytes>
```

- 键在 `(authenticated principal, endpoint, key)` 下唯一；不得全局跨用户去重。
- Server 对经 schema 验证后的 create intent 做 canonical digest；不把 cookie/bearer、
  `Origin`、trace header 等传输字段纳入 digest。
- 相同键+相同 digest 返回同一 Session 结果；相同键+不同 digest 返回 `409`。
- 不带 header 的现有 Web/CLI 客户端保持当前语义。

### 2.2 响应

- 首次成功：`201`，正常 Session response；
- 已完成的重放：`200` 或 `201`，加 `Idempotency-Replayed: true`，body 中 Session id 必须一致；
- 同键不同 intent：`409 idempotency_key_reused`；
- 前一请求仍在进行：`409 idempotency_in_progress` 或有界 `202`，必须附带可稳定查询的 result URL；
- 服务端确定失败且已回滚：稳定错误码；不得把部分创建报为可安全重试。

## 3. Server 持久化语义

只加 header 不足够。Server 需要一个 durable create-result resource：

```text
owner_id
idempotency_key_hash
request_digest
session_id                 # reserve 时即固定
state: reserved|creating|committed|failed
response_schema_version
created_at / updated_at / expires_at
```

强约束：

1. `(workspace, owner_id, idempotency_key_hash)` 数据库唯一；
2. 赢得 reserve 的 transaction 同时固定 `session_id` 和 request digest；
3. 后续每个 create 步骤都对该固定 `session_id` 幂等；重放不得重新生成 id、
   worktree、artifact、permission 或 Host launch；
4. `committed` 只在 Session 可通过公开 get API 读取、creator ACL 已成立且 initial
   request 的持久副作用完成后设置；
5. Server 崩溃后由同键重试或内部 reconciler 续做 `reserved|creating`，不由客户端猜测；
6. 如果 AP DB 与 operational DB 是分离的，使用可恢复 saga，不假设跨 DB ACID；
7. result retention 至少覆盖最大 client retry/reconcile 窗口，删除前不删 Session 结果映射。

## 4. 精确查询

推荐同时提供二选一：

```http
GET /v1/session-create-results/{url-encoded-idempotency-key}
```

或保证对同一 POST 重放始终能返回已保存结果。另外可加 server-side label
filter 改善对账规模，但 label filter **不能代替** create-result resource。

## 5. 必须的上游测试

1. 100 个并发相同键+相同 body，只有一个 Session/permission/worktree/launch；
2. 相同键不同 body 稳定 `409`；
3. 在 reserve、conversation row、metadata、labels、permission、Host bind、response 写出前逐点 kill，
   恢复后同键得到同一 id；
4. AP/operational DB 分离模式下做同样的故障注入；
5. 两个用户可重用相同 opaque key，但不能查询或控制对方结果；
6. 旧客户端无 header create 无回归；
7. result 不存 request 中的 prompt、credential、workspace 全文或 response transcript。

## 6. OC 接入规则

- 该合同进入新的固定 Omnigent commit 后，Provider 可把 create unknown 从 operator reconcile 升级为自动
  重放/查询，并将交付语义从 at-most-once 明确提升；不再把它误写成 session-scoped Agent 的 production gate。
- OC 仍保留 Intent reservation/send fence；Server idempotency 是跨网络结果稳定性，不代替
  OC 的业务授权和 binding transaction。
- Provider 传递原始 opaque key 或定长 hash，不在 title/label 中泄露 Card/Project 信息。
- 若必须短期 overlay，overlay 必须是可以对固定 clean tree 重现应用、单独签名/生成
  SBOM 的 Server artifact；不允许在运行容器内手改源码。

# P2 · 用户维度串台猎杀(红队式)

| | |
|---|---|
| **层** | L5 全景 · 治理层 |
| **臂** | ① 浏览器 · ④ Zone-0 裁判 · 真公网入口 |
| **花费** | 零(不调模型) |
| **状态** | ✅ 2026-08-05 首份基线 **4/0 全绿** |

## 为什么不走快乐路径

用户维度(W0–W6)刚落地,**最没被测过、且失败即事故**。team/core/skills/oc-user-dimension.md 立的四条不变式里
有三条是**负例** —— 它们只有在被攻击时才显形,平时怎么点都是绿的:

| 不变式 | 断言 | 撞法 |
|---|---|---|
| `X-OC-Principal` 入口必剥 | `P2_HEADER_STRIP` | 直接往**真公网**塞伪造身份头(剥头是网关的活,打本机 panel 不算数) |
| 认不出身份 = 匿名,不是创始人 | `P2_NO_FOUNDER_FALLBACK` | 什么都不带去取数据 —— 兜底成 founder 的代码常长在"取不到就用默认值"这种善意里 |
| 缓存键必须含 principal | `P2_CACHE_PRINCIPAL` | founder 先灌满缓存,TTL 内用匿名身份打同一端点,看能不能漏出来 |
| 一个资源恰好一个 owner | `P2_OWNER_UNIQUE` | 抽查 WorkItem 的 `created_by_ref` 必须单一非空 |

## 一个值得记住的假红

第一版按 `owner` / `created_by` 断言归属,22 个 WorkItem 全判成「归属缺失」——
**假红,且指向产品**。真实字段名是 `created_by_ref`(值形如 `principal://founder`)。
这正是铁律 8(oracle 分级、先分类再定性)存在的理由:否则会拿测试缺陷去冤枉产品。

## 跑

```bash
./p2-tenancy-redteam/journey.sh
```

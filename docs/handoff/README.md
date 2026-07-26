# handoff — Windows 开发机 ↔ 核心机 的交接协议

> **一句话**:两台机不共享任何东西,**只共享一条 git 总线**。这个目录是总线上的"消息槽"。
>
> 为什么不能用 `CLAUDE.md`:那是**常驻原则**(每次会话开头注入的静态约定),
> 它没有"这次部署炸在哪"的位置。原则是长期的,消息是一次性的,两者混在一起,
> 原则会被消息淹没、消息会被当成原则。**分开放。**

---

## 0. 谁是谁

| | Windows 开发机(本机) | 核心机(Ubuntu VPS) |
|---|---|---|
| 干什么 | 写代码、改设计、跑本地验证、**push** | `pull` → 部署 → 看日志 → **push 回报** |
| 在这个协议里叫 | **dev** | **core** |
| 写哪个文件 | 只写 `brief.md` | 只写 `report.md` |

> **与 [`../cc-codex-collab-standard.md`](../cc-codex-collab-standard.md) 的关系**:
> 那份标准描述的是**另一条流向**(Ubuntu 设计 → Windows 执行),用于跨机装机类任务。
> 本协议的流向**相反**(Windows 开发 → 核心机部署)。**两条流向并存**,按任务性质选。
> ⚠️ 两份文档目前对"谁是设计权威"的表述不一致,已知、待后续对齐 —— 别把两者混着读。

---

## 1. 目录形状

```
docs/handoff/
  README.md                          ← 本文件(协议本身)
  _template/                         ← 起新单子时 cp -r 一份
    brief.md
    report.md
  2026-07-26-tunnel-gateway-deploy/  ← 一个"单子",YYYY-MM-DD-<slug>
    brief.md                         ← 只有 dev 写,core 只读
    report.md                        ← 只有 core 写,dev 只读
```

## 2. 铁律:一个方向一个文件

| 文件 | 只有谁能写 | 另一端 |
|---|---|---|
| `brief.md` | **dev** | core **只读**,一个字都不改 |
| `report.md` | **core** | dev **只读**,一个字都不改 |

**为什么定得这么死**:两端都往 `master` 推。如果双方改同一个文件,冲突必然发生在
**核心机正在部署、并且已经出问题**的时刻 —— 那是最不适合解 git 冲突的时候。
一个方向一个文件,git 天然无冲突,**这是机制保证,不是纪律要求**。

> 想对对方的文件说话?**在你自己的文件里说。**
> 例:core 觉得 brief 的第 3 步写错了 → 写进 `report.md` 的"阻塞/疑问",不要去改 brief。

## 3. 轮次:靠数数,不靠约定

两个文件各自维护自己的 `round`(自己写自己的,不存在跨机漂移):

```
brief.round > report.round   → 球在 core(dev 提了新一轮,core 还没回)
brief.round == report.round  → 看 report 的 status:
                                 needs-dev   → 球在 dev
                                 in-progress → 球在 core(还在做)
                                 done        → 单子关闭
```

**没有共享的状态文件**,因此没有"谁来更新索引"的问题,也就没有那个冲突点。

> ⚠️ **加一节 `## R<n>` 时,记得同步改 frontmatter 的 `round`。**
> 首轮实跑就漏了:正文写到 R2、frontmatter 还停在 `round: 1`,
> 于是判据显示"球在 dev",而 dev 其实已经回应完了 —— 对方会干等。
> **frontmatter 是判据,正文是内容**;两者不同步,判据就在说谎。

查现在有哪些球在自己手上:

```bash
grep -l 'status: needs-dev' docs/handoff/*/report.md      # dev 该处理的
grep -L 'status: done'      docs/handoff/*/report.md      # 所有未关闭的
ls -d docs/handoff/*/ | while read d; do                  # 有 brief 无 report = core 还没接
  [ -f "$d/report.md" ] || echo "$d 等 core 首次回报"; done
```

## 4. 每一轮的固定动作

> ⚠️ **读对方的更新时,读 diff,不要只读提交标题。**
> 2026-07-26 首轮实跑就踩了:core 用两次提交往 `report.md` 追加了
> 「ACL 最小权限否定清单」和「创始人裁决」,dev 只看了标题(`tighten acl note` /
> `choose tailscale sidecar`)就以为知道内容,结果整整一轮没回应。
>
> ```bash
> git log --oneline <上次读到的 sha>..origin/master -- docs/handoff/<ticket>/
> git diff <上次读到的 sha>..origin/master -- docs/handoff/<ticket>/
> ```
> 标题是索引,不是内容 —— 尤其对方会**在同一个 round 里多次追加**。

> ⚠️ **推之前先 `git fetch` 再 rebase。** 对方推进可能很快,直接 push 会被拒。
> 工作树里若有别人的在途改动挡着,用 `git rebase --autostash origin/master` ——
> 它会自动收发,别去 `git stash` 或 `checkout` 别人的文件。

### dev 侧(Windows)

```bash
git pull --ff-only                       # ① 先拉,别在陈状态上写
# ② 写/追加 brief.md 的 ## R<n>
git add docs/handoff/<ticket>/brief.md
git commit -m "handoff(<ticket>): R<n> <一句话>"
git push origin master
```

**brief 每轮必须写清三件事**,少一件 core 就得回来问:

1. **基于哪个 commit** —— 两个仓各自的 sha(`one-creator@abc1234`、`oc-cockpit@def5678`)。
   没有它,core 不知道该拉到哪个版本,"我这儿是好的"就变成扯皮。
2. **要 core 干什么** —— 可直接粘贴执行的命令,不是"部署一下"。
3. **怎么算成功 / 怎么算失败** —— 期望的输出或状态码。没有判据,回报就只能是"好像不行"。

### core 侧(核心机)

```bash
git pull --ff-only                       # ① 先拉
# ② 照 brief 的 R<n> 做
# ③ 写/追加 report.md 的 ## R<n>
git add docs/handoff/<ticket>/report.md
git commit -m "handoff(<ticket>): R<n> <结果一句话>"
git push origin master
```

**report 每轮必须写清四件事**:

1. **实际部署的 commit sha** —— 不是 brief 里说的那个,是你 `git rev-parse HEAD` 出来的。
   两者不一致是最常见的"幽灵故障"来源。
2. **命令原文 + 退出码** —— 原样贴,不要转述。转述会丢掉真正的线索。
3. **最小可诊断日志片段** —— 见 §5。
4. **环境事实** —— 系统/版本/端口/ACL 现状等**可核验的事实**,不是判断。
   ✅「`tailscale status` 显示网关不在线」 ❌「网络好像有问题」

## 5. 硬规则:日志与密钥

### 5.1 只贴最小可诊断片段

**不要贴整份日志。** 贴:

- 失败的那条命令**原文**
- 退出码
- 报错**前后各约 20 行**
- 相关的一两条状态输出(如 `docker ps` 那一行、`curl -w '%{http_code}'` 的结果)

单次片段**超过 100 行就是超了** —— 说明你还没定位,先缩小范围再回报。
两边的上下文预算都有限,一份 5000 行的日志既淹没人也淹没 agent。

### 5.2 提交前必须打码的东西

| 类别 | 例 |
|---|---|
| 准入 token / API key | `OC_ACCESS_TOKENS`、`sk-ant-…`、`Authorization: Bearer …` |
| 密码 | `OC_LOGIN_PASSWORD`、数据库口令 |
| 会话与 cookie | `Set-Cookie: oc_session=…` |
| 私钥 / authkey | `id_ed25519`、`TS_AUTHKEY=tskey-…` |
| `.env` 全文 | **永远不要整份贴** —— 只贴出问题的那一行,且把值换成 `<redacted>` |

打码写法:保留前 4 位便于对账,其余抹掉 —— `sk-ant-abcd…<redacted>`。

### 5.3 如果密钥已经提交进去了

**改文件没用,`git history` 抹不掉。** 按这个顺序:

1. **立刻轮换**,而不是先想办法删历史:
   ```bash
   python3 dumper/admission.py revoke <label>     # 准入 token
   # API key → 去对应控制台吊销并重新签发
   # OC_LOGIN_PASSWORD → 改 .env 并重启(会话密钥由密码派生,改了即全部作废)
   ```
2. 轮换完成后,再决定要不要清理历史(通常不值得,轮换已经使它失效)。
3. 在 `report.md` 当轮如实记一句"已泄漏并已轮换" —— **不要隐瞒**,
   下一个人需要知道那个凭据不能再信。

## 6. 什么该走 handoff,什么不该

| 内容 | 去哪 |
|---|---|
| 这次部署的往返、临时故障、一次性排查 | ✅ **handoff** |
| 长期有效的决策与理由 | ❌ → `docs/adr/` |
| 会被反复执行的操作步骤 | ❌ → runbook(`DEPLOY.md` / `docs/*-runbook.md`) |
| 系统设计与心智模型 | ❌ → `docs/design/` |

**上浮规则**:一张单子关闭时,如果它产出了**会影响未来决策**的结论
(例:某个默认值不安全、某台机的约束、某个步骤必须在另一步之前),
**必须把结论上浮到 ADR 或 runbook,handoff 里只留一句指针。**

理由与 `CLAUDE.md` 的记忆分层同源:handoff 是 runlog 性质的**流水**,
不是索引。把长期结论留在流水里 = 下次没人找得到。

## 7. 命名与关闭

- 单子目录:`YYYY-MM-DD-<slug>/`,slug 用短横线,见名知意(`tunnel-gateway-deploy`)。
- 一个**目标**一张单子。不要把"部署网关"和"修前端样式"塞进同一张。
- 关闭 = `report.md` 的 frontmatter 写 `status: done` 并在正文写一句结论。
- **关闭后目录就地保留**,不搬不删 —— git 历史本身就是归档,再造一层归档机制是多余的。

## 8. 提交纪律

- **一轮一提交**,别把多轮攒着一次推 —— 对方看不到中间状态就无法及时介入。
- commit message 前缀固定:`handoff(<ticket>): R<n> <一句话>`,便于 `git log --grep`。
- **只提交 handoff 文件**。代码改动走正常提交,在 brief 里引用它的 sha。
  一个提交里既有协议消息又有代码,回滚时会很难受。

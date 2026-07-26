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
| 写哪类消息 | 只写 `NNN-dev-brief.md` | 只写 `NNN-core-report.md` |

> **与 [`../cc-codex-collab-standard.md`](../cc-codex-collab-standard.md) 的关系**:
> 那份标准描述的是**另一条流向**(Ubuntu 设计 → Windows 执行),用于跨机装机类任务。
> 本协议的流向**相反**(Windows 开发 → 核心机部署)。**两条流向并存**,按任务性质选。
> ⚠️ 两份文档目前对"谁是设计权威"的表述不一致,已知、待后续对齐 —— 别把两者混着读。

---

## 1. 目录形状

```
docs/handoff/
  README.md                          ← 本文件(协议本身)
  _template/                         ← 起新单子时照抄
    NNN-dev-brief.md
    NNN-core-report.md
  2026-07-26-tunnel-gateway-deploy/  ← 一个"单子",YYYY-MM-DD-<slug>
    001-core-report.md               ← 每条消息一个文件,写完即不再改
    002-dev-brief.md
    003-core-report.md
    004-dev-brief.md
```

**文件名 = `<三位序号>-<side>-<kind>.md`**,序号**全局递增、两端共用一条序列**。

## 2. 两条铁律

### ① 一条消息一个文件,**写完推上去就不再改**

要补充、要更正、要改主意 —— **都写下一条消息**,不要回头编辑已推的那条。

**为什么**(三条都是 2026-07-26 首个单子真实踩到的):

1. **改已推的文件 = 对方会漏读。** core 曾用两次提交往同一个 `report.md` 追加
   「ACL 最小权限清单」与「创始人裁决」,dev 看到的只是"某个已读文件又变了",
   于是只扫了提交标题就跳过 —— 整整一轮没回应。
   **新消息是一个新文件**,在 `git status` / `ls` 里藏不住。
2. **不可变 = 真正零冲突。** 一个方向一个文件已经很安全,但"双方各自反复改自己的长文件"
   仍会在 rebase 时制造无谓摩擦;写完不改则连这点摩擦也没有。
3. **防误操作。** dev 曾因终端故障把同一段 R3 追加了两次,只能事后手工截断。
   不可变文件从机制上排除这类事故。

### ② 序号全局共用,不是各记各的

旧方案让两边各自维护 `round`,结果**同一次交换,dev 记成 R2、core 记成 R1** ——
判据当场失真。序号写在**文件名**里、两端共用一条序列,就不存在漂移:
**文件名即事实,不需要谁去同步一个字段。**

> 想对对方那条消息说话?**在你自己的下一条里说。**
> 例:core 觉得 002 的第 3 步写错了 → 写进 `003-core-report.md`,不要去改 002。

## 3. 轮到谁:看最后一条

```bash
ls docs/handoff/<ticket>/ | sort | tail -1
```

| 最后一条是 | 球在 |
|---|---|
| `*-dev-brief.md` | **core** |
| `*-core-report.md` 且 `status: needs-dev` | **dev** |
| `*-core-report.md` 且 `status: in-progress` | **core**(还在做) |
| `*-core-report.md` 且 `status: done` | 单子关闭 |
| 任意消息带 `kind: closeout` | **不开球**,归档性质 |

> **关闭是粘性的:一旦某条 report 写了 `status: done`,这张单子就关了,后面再来消息也不重开。**
>
> 2026-07-27 实跑撞到:core 用 012 关了单,dev 随后发 013 交代"012 点名的五条后续项落到哪了"
> —— 内容有价值(对方问过,该给答复),但按"看最后一条"的原始规则,
> 一条 `*-dev-brief.md` 会把球又踢回 core,而其实**没有任何事等它做**。
>
> 所以收尾性的消息标 `kind: closeout`,并在正文头一行写明"不需要回复"。
> 真要重开(比如上线后发现回归),**开新单子**,不要往已关的单子里续 —— 那会让
> "这张单子结束了没有"重新变成一个要靠读全文才能回答的问题。

**没有共享的状态文件**,也不需要同步任何计数器 —— 判据完全来自文件名与最后一条的 frontmatter。

查所有未关闭的单子:

```bash
for d in docs/handoff/*/; do
  last=$(ls "$d" | grep -E '^[0-9]{3}-' | sort | tail -1)
  [ -z "$last" ] && continue
  # 关闭是粘性的:任意一条 report 写过 done 就算关,不只看最后一条
  grep -lq 'status: done' "$d"*-core-report.md 2>/dev/null && continue
  echo "$d  ← 最后一条:$last"
done
```

查我上次读到 003 之后有什么新的:

```bash
ls docs/handoff/<ticket>/ | grep -E '^[0-9]{3}-' | sort | awk -F- '$1>003'
```

## 4. 每一条消息的固定动作

> ⚠️ **先看有没有新文件,再动手。** 新消息一定是新文件,不会是"某个旧文件变了":
>
> ```bash
> git pull --ff-only
> ls docs/handoff/<ticket>/ | grep -E '^[0-9]{3}-' | sort   # 有没有比我上次读的序号大的
> ```
>
> 这条规则本身来自一次真实事故:旧方案下 core 往已推的 `report.md` 追加了两次实质内容,
> dev 只扫了提交标题就跳过,整轮没回应。**新文件藏不住,追加会。**

> ⚠️ **推之前先 `git fetch` 再 rebase。** 对方推进可能很快,直接 push 会被拒。
> 工作树里若有别人的在途改动挡着,用 `git rebase --autostash origin/master` ——
> 它会自动收发,别去 `git stash` 或 `checkout` 别人的文件。

### dev 侧(Windows)

```bash
git pull --ff-only                                  # ① 先拉,别在陈状态上写
ls docs/handoff/<ticket>/ | sort | tail -3          # ② 看最后几条,取下一个序号
# ③ 新建 docs/handoff/<ticket>/00N-dev-brief.md
git add docs/handoff/<ticket>/00N-dev-brief.md
git commit -m "handoff(<ticket>): 00N dev <一句话>"
git push origin master
```

**每条 brief 必须写清三件事**,少一件 core 就得回来问:

1. **基于哪个 commit** —— 两个仓各自的 sha(`one-creator@abc1234`、`oc-cockpit@def5678`)。
   没有它,core 不知道该拉到哪个版本,"我这儿是好的"就变成扯皮。
2. **要 core 干什么** —— 可直接粘贴执行的命令,不是"部署一下"。
3. **怎么算成功 / 怎么算失败** —— 期望的输出或状态码。没有判据,回报就只能是"好像不行"。

### core 侧(核心机)

```bash
git pull --ff-only                                  # ① 先拉
ls docs/handoff/<ticket>/ | sort | tail -3          # ② 取下一个序号
# ③ 照最后那条 brief 做,然后新建 00N-core-report.md
git add docs/handoff/<ticket>/00N-core-report.md
git commit -m "handoff(<ticket>): 00N core <结果一句话>"
git push origin master
```

**每条 report 必须写清四件事**:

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
3. 在**下一条消息**里如实记一句"已泄漏并已轮换" —— **不要隐矞**,
   下一个人需要知道那个凭据不能再信。
   (已推的消息不可改 —— 但那只是“别改文件”,**不是“不用轮换”**;密钥一旦推上去就必须当作已泄漏。)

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
- 消息文件:`<三位序号>-<side>-<kind>.md`,例 `003-core-report.md`。
  三位是为了 `sort` 能正确排序(否则 `10` 会排在 `2` 前面)。
- 一个**目标**一张单子。不要把"部署网关"和"修前端样式"塞进同一张。
- 关闭 = **最后一条 report** 的 frontmatter 写 `status: done`,并在正文写一句结论。
- **关闭后目录就地保留**,不搬不删 —— git 历史本身就是归档,再造一层归档机制是多余的。

> 历史单子里可能还有 `brief.md` / `report.md` 这种旧形式(2026-07-27 之前的方案:
> 一个方向一个长文件、内部分 `## R<n>`)。**不要回头改写它们** ——
> 它们是当时的事实记录;新消息一律用编号文件。

## 8. 提交纪律

- **一条消息一提交**,别把多条攒着一次推 —— 对方看不到中间状态就无法及时介入。
- commit message 前缀固定:`handoff(<ticket>): <序号> <side> <一句话>`,
  例 `handoff(2026-07-26-oc-cockpit-deploy): 005 dev 密钥分流已修`。便于 `git log --grep`。
- **只提交 handoff 文件**。代码改动走正常提交,在 brief 里引用它的 sha。
  一个提交里既有协议消息又有代码,回滚时会很难受。
- **推完就不要再改那个文件**(§2 ①)。发现写错了 → 写下一条更正,
  并在新消息开头点明"更正 00N 的哪一点" —— 这样对方读到的是完整因果,不是一个被悄悄改过的历史。

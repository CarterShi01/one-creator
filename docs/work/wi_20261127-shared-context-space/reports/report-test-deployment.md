---
doc: report
report_kind: handoff
title: "共享上下文空间：测试与部署机接棒操作单"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261127"
summary: "以不可变源码、真实数据副本、双 Agent、原生核心迁移与跨机分享完成剩余验收；明确停写、对账和回退，不把本机合同测试当生产通过。"
---

# 测试与部署机接棒

## 0. 交付身份与禁止事项

- 开发基线 `ef4ab80c858201f0f814ce6586aa14e48981d377`；主实现提交
  `5592465f4856c9aff6a5cfbacaf6612a0614afd6`。
  2026-11-29 所有者明确授权合入远端 master，测试机从合并后的 master 接棒；
  必须记录实际拉取的提交并确认包含主实现，不沿用先前仅含开发分支的离线包作为集成验收基线。
- Contexture 锁定源码 `202b414d0318773d304e3b54724ff4e1ba46f077`，Python 3.12；
  按仓库 source manager/锁文件恢复，不使用其他工作区可导入的 1.1.0 或任意升级 SDK。
- 开发机原用户工作区未修改；未操作生产、未做真实 Send、未覆盖已发布版本或签名。
- 保留一级导航、ResourcePage/Ribbon/Review/Activity、模块四层和 managed graph，
  不以测试困难为由绕开授权、迁移 authorizer、原生指令审阅、权限屏障或备份安全条件。
- 不执行“旧二进制覆盖新数据”回滚，不删除新列/历史，不强行改旧包版本字段导入。

开发机结果与已知失败见[实施记录](report-implementation.md)；
精确 owner 合同见 [Project](report-project-content.md) / [Team](report-team-methods.md)。

### 0.1 从合并后的 master 接棒

先确认测试机工作区干净；有本地改动或分支分歧就停止，不执行 reset/强制覆盖。

```powershell
git status --short
git fetch origin master
git switch master
git pull --ff-only origin master
git merge-base --is-ancestor 5592465f4856c9aff6a5cfbacaf6612a0614afd6 HEAD
git log -1 --format="%H %cI %s"
```

`merge-base` 必须退出 0。记录该不可变 HEAD，用它构建、测试与试部署，避免测试期间继续拉代码而混淆结果。
同步纳入上游 `0de0773c0415f2d975592e12e7f724e90bcabd8a` 的发行/运行时修复：
已发布版本保护、签名模块不依赖启动目录、由目标 runtime 协调宿主集成。
不得为适配本次业务改动退回旧启动或更新链。

### 0.2 测试和试部署顺序

1. **隔离 fresh 环境**：初始化、构建、基础及组合旅程通过后再进入下一层。
2. **真实数据副本**：备份可恢复、停写、Work/文件/原生图三层对账和中断回退演练，不能只测空库。
3. **独立测试实例试部署**：记录构建来源、数据根、运行版本、健康与实际 Agent/分享回执，不使用生产数据根。
4. **正式环境**：由所有者根据测试报告另行批准迁移/灰度窗口和发布；合入 master 本身不代表这些已完成。

## 1. 先建立隔离验收环境

1. 使用新数据根，不指向真实用户工作区或线上数据。记录 commit、依赖摘要、OS、数据库/内容/原生图位置。
2. fresh 实例走正式初始化流程，而不是只建表；Native fresh init 在 Account 和 Team 都显式激活后才写 marker。
   仅针对临时测试 fixture，可在 SQL 初始化完成、无活动事务时使用：

   ```python
   from oc_app.bootstrap.owner_import import initialize_empty
   initialize_empty(dataset="team", factory=services.relational)
   ```

   这不是对已有真实 Team 运行 empty 初始化的授权；旧实例必须核对其既有激活/导入状态。
3. cold 编译检查需要配置 `OC_STORAGE_ROOT`，可以用尚不存在的隔离路径；
   编译不应创建业务存储。不能因为缺少环境变量就修补业务逻辑。
4. 新旧版本分别用独立数据根。旧接收兼容测试不得让旧程序直接连接已升级数据库。
5. 记录两个真实 Agent 的厂商、版本、接入方式、各自有效权限和本机执行目录；不把凭据粘贴进报告。

## 2. 先复跑开发机可重复检查

下面用 Windows 命令形式；Linux 使用同一模块名和相应路径分隔符。
安装了项目锁定环境时可用 `uv run python` 替代显式的 `py -3.12`。

```powershell
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_work_affairs oc_app.tests.test_work_inputs oc_app.tests.test_work_objectdb_store oc_app.tests.test_shared_result_retention oc_app.tests.test_shared_context_space -v
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_project_universal_resources oc_app.tests.test_team_methods oc_app.tests.test_team_method_portability oc_app.tests.test_team_space_version -v
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_resource_package oc_app.tests.test_project_portability oc_app.tests.test_team_portability oc_app.tests.test_account_sharing oc_app.tests.test_sharing_http oc_app.tests.test_account_sharing_mcp -v
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_runtime_instruction_reviews -v
py -3.12 -X utf8 -B -m oc_app.tests.check_work_planning
py -3.12 -X utf8 -B -m oc_app.tests.check_work_context
py -3.12 -X utf8 -B -m oc_app.tests.check_work_leases
py -3.12 -X utf8 -B -m oc_app.tests.check_project_knowledge_promotion
py -3.12 -X utf8 -B -m oc_app.tests.check_project_official_package
py -3.12 -X utf8 -B -m oc_app.tests.check_space
py -3.12 -X utf8 -B -m oc_app.tests.check_http_api
py -3.12 -X utf8 -B -m oc_app.tests.check_human_single_facade
py -3.12 -X utf8 -B tools\verification\check_domain_layout.py
py -3.12 -X utf8 -B -m oc_app.tests.check_actions
py -3.12 -X utf8 -B tools\architecture\generate_graph_seed.py --check
py -3.12 -X utf8 -B tools\architecture\generate_mcp_role_map.py --check
py -3.12 -X utf8 -B tools\distribution\compile_capability_manifest.py --check
py -3.12 -X utf8 -B -m contexture.cli check
npm --prefix frontend\workspace test
npm --prefix frontend\workspace run typecheck
npm --prefix frontend\client run build
npm --prefix frontend\web run build
```

桌面测试从 `frontend\client` 执行：

```powershell
npm run test:ui-contract -- desktop-workspace.spec.ts shared-context-space.spec.ts --workers=2
```

11 月 27 日开发分支为 49/50，旧失败是离线用例过时 selector。
本次合并的上游已把该 selector 改为当前连接提示的实际可访问语义；
合并后已重新验证 **50/50 通过**，不沿用旧失败数。
继续验证离线/恢复，不恢复已退休离线壳，不允许未上线 Agent 伪装可用。
合并后共享前端全单测 **215/215**、67 项核心/指令审阅测试与两个 production build 通过；
154 份 ADR 的生命周期检查全通过，仅有 3 条非阻塞历史建议。
这些结果不能替代无 mock 的实际业务旅程，完整结果见实施记录的 master 集成验证。

## 3. Linux/原生持久化必须补的门

```powershell
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_graph_http -v
py -3.12 -X utf8 -B -m unittest oc_app.tests.test_graph_managed oc_app.tests.test_graph_native oc_app.tests.test_graph_team_drafts -v
py -3.12 -X utf8 -B storage\storage-ops\selftest_relational.py
py -3.12 -X utf8 -B storage\storage-ops\selftest_oc_owned_preflight.py
```

- managed HTTP 真实旅程的 Team 激活 fixture 已补齐；开发机随后完成业务断言，但跨线程 SQLite
  临时目录退出仍 WinError 32，所以整条命令未标通过。要在 Linux 完整复跑，而非忽略异常。
- 本机已过 frozen identity、初始化、生产前缀与 additive compatibility 四项；
  其余正式备份、句柄、进程中断、恢复和 POSIX 安全文件条件继续按原存储策略验证，不放松保护。
- 既有部分 legacy native 测试把内置 Profile 数量写死 38，而当前源码为 34；
  先核对实际图和行为，不为绿灯恢复退休成员或盲改所有数字。
- 对真实已有 native 图，用当前 core preview/admit/commit/release 流程升级；
  检查旧 ID/用户节点、受保护程序审阅、请求级 catalog pin、发布失败后的可解释状态。
  不重 seed 覆盖用户图，编译生成物不代表实例已升级。

## 4. 真实旧数据副本迁移操作

### 4.1 统一备份与停写

1. 取得所有者明确批准，在维护窗口停止本实例写入口、sweeper 与执行领取；让现有租约结束/交还并确认静默。
2. 用正式工具备份数据库、内容根、原生图及配套配置，记录不可变摘要；先验证备份能在隔离环境恢复。
3. 数据库、正文、原生图不是一个跨域原子事务；分别记录当前阶段、接受清单、回退点和已提交事实。
4. 备份里不包含所有厂商聊天和执行现场，不声称可以恢复外部副作用。

### 4.2 Work 稳定边界

> 2026-11-30 更正（[ADR 0177](../../../adr/0177-upgrades-never-wait-for-an-operator-and-review-corrections.md)）：
> 旧行现在由存储在首次读写时自动落定，本节的离线应用步骤不再是升级的必经步骤，
> 也不再有“不要启动普通写流量”的要求。下面第一条命令仍可在副本上预览映射；
> 第二条的 `--accept-digest` 要传清单里的 `digest` 字段，不是 `source_digest`。
> 现行验收步骤见[评审修复交接](../../../briefs/review-fixes-20261130-handoff.md)。

隔离副本升级结构后，旧行仍保留 NULL，直到第一次读写。

```powershell
py -3.12 -X utf8 -B -m oc_app.modules.work.adapters.boundary_admin --database "<绝对数据库路径>"
py -3.12 -X utf8 -B -m oc_app.modules.work.adapters.boundary_admin --database "<绝对数据库路径>" --manifest "<已审阅清单绝对路径>" --accept-digest "<同一预演的源摘要>"
```

第一条只输出精确预演。保存原始对象，核对完整映射和两类边，不手抄虚构样例取代它。
第二条只对同一摘要/映射应用。开放租约、源变化、遗漏、歧义或非法目标应明确拒绝。
核对全部 Task ID、Root 归属、Project、序列高水位、评论/事件/租约数、Context 和幂等键没有丢失。
再跑两事项共享前置、拆分保留 Root、隐含环拒绝、成员加入与最终完成竞态。

### 4.3 Project 布局与认可

1. 先用 owner `preview_resource_layout_migration`，逐项核对源/目标、字节数、摘要、旧 URI 和 blockers。
2. 只把完整原 plan 交 `apply_resource_layout_migration`；未知布局、冲突、符号链接和预算超限应阻断。
3. 每阶段中断后用同一 plan/recovery key 续做；不重放已经移动或回收的字节，不把空目录/tombstone 丢掉。
4. 检查普通中文/emoji 文件名、任意目录二进制、空目录、移动、回收、单文件与目录历史恢复，
   正文/历史、分类、来源、metadata revision 与精确认可 ETag 都一致。
5. 普通 metadata 编辑不能写 curation；认可后改正文应显示 `modified_after_curation`。
   分享/Space 导入的源认可仅进外来 lineage，不能获得本地认可。
6. 已冻结分享草稿的附件 bytes/package digest 和收件人绑定须保持，不因物理整理重造草稿。

## 5. 六条真实用户验收

1. **只组织主题。** 创建无 Type/目标/仓库的项目和子主题，任意文件夹放材料、分类和附件；
   只有一棵完整树。不要自动创建 Work/Team，普通子目录不自动升格。
2. **只借用方法。** 保存/找到无 Hand 职责与 Skill，读精确版本并复制给 Agent；
   不创建 Task、不装插件，不能当可派发 Profile。显式方法 URL 刷新与前进后退一致。
3. **轻量事项到真实接力。** 无项目只记标题，补验收，选择有权材料与方法；
   Agent A 领取、写 notes/结果并交还，Agent B 在同一 Task 接续。不是另建任务、搬走身份或依赖完整聊天。
4. **复杂事项。** 原事项拆分 ID 不变；两事项共用一个前置；事项级前置阻止成员抢跑；
   成员活跃时整件事进度准确；暂停/继续/停止的领取闸门、逐租约记录与外部未确认都可见。
5. **一次成果三分流。** 选择值得保留的部分，分别写项目候选、Team 草稿、后续事项；
   源读与目标写权分开，来源版本变化必须重审；逐项回执不重复、不中途伪造整体成功。
6. **真实私有分享。** 已知正确官网 origin、真实账号、私有源与目标 OC，
   走 L01-L04 链接打开/连接返回/授权只读解析/目标导入；人类最终 Send，
   验证 accepted/received/imported/active 区别、旧 receiver 明确不兼容及来源不提升为本地信任。

逐项记录页面 URL、稳定 ref、版本/摘要、操作前后状态和回执，不上传凭据或未授权正文。
完整 [A01-A24](../context/spec.md#13-验收场景与可测量门) 不能只凭截图或一个 200 响应签收。

## 6. 故障与发布签收

- 精确验证 32/33 来源、UTF-8 1 byte 边界、必需超预算、权限撤回和旧 generation 不可用，
  不允许默认最新版、无关正文抢预算或把缺口变成成功空值。
- 注入正文写成后收据失败、metadata 绑定失败、native head/CAS 变化与发布失败；
  回执必须承认 committed，先查单/对账，不重放已提交步骤。
- Space v2 包含根标记与专有载荷前缀；旧接收器零业务写入。Web 导入界面压缩包上限 64 MB，
  服务内部还检查单文件/文件数/解压总预算；超限必须明确失败，不静默截断。
- 全量迁移/备份回退必须在副本演练后再申请生产窗口。已启用新语义后，旧二进制不能直接解释数据。
- 新发布版本由发布机分配；不得覆盖已发布 0.5.12、0.5.13 等版本的字节、签名或校验和。
  试部署使用明确测试制品；当前源码的版本号不是复用既有正式发布标识的授权。
- 发布前检查源码白名单、锁依赖、前端独立制品、native seed/manifest/受保护指令审阅、
  数据迁移/备份与正式签名。用户现场未通过，不得只因 build 成功就公开“全部可用”。
- 最终把通过/未验证/已知缺陷/后续事项分别交所有者确认，再执行受控启用。

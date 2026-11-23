# 动作提示词：交接

> 日期：2026-11-23。分支 `feat/action-prompts`，从 master `35ba40c05` 拉出，未合入 master，未推送。
> 规范：[OC action writing guide](../design/30-interfaces/action-writing.md)（英文）。前序：[模块收拢交接](module-consolidation-handoff.md)。

## 一、结论

OC 内置动作背后的提示词按一份写作规范全部重写：29 个交给 Agent 的动作、共用开头 `ENTRY`、个人助理 Skill。
「归档这次会话」改成对话结束时的唯一入口（三栏分拣，对话里同意，分别落到项目、团队、工作）；
新增一个工具 `agent/record-session`，让 Agent 页的会话列表显示一次会话产出了什么。
按钮名和那一句话一个字没改；提示（hover）重写；Agent 读到的文字全部改成英文。
开发机上后端检查 130 项、失败 5 项，与本分支起点完全相同，没有新失败；前端和文档检查通过。
真实 Agent 里的表现没有验证，见第六节的测试机清单。

## 二、语言约定（产品负责人 2026-11-23 的要求）

| 文字 | 语言 | 位置 |
|---|---|---|
| 共用开头 `ENTRY` | 英文 | `oc_app/capabilities/actions.py` |
| 每个动作的流程 | 英文 | `oc_app/capabilities/<模块>/actions/<名字>.md`（29 个） |
| 每个动作的路由卡 `description` | 英文（原本就是） | `oc_app/capabilities/<模块>/actions.py` |
| 个人助理 Skill 的正文 | 英文 | `oc_app/capabilities/automation/personal_assistant.md` |
| 本次改动或新增的工具说明：`agent/record-session`、`team/create-draft`，以及 `agent` 根说明里的会话协议 | 英文 | `oc_app/capabilities/agent/sessions.py`、`oc_app/capabilities/team/management.py` |
| 写作规范 | 英文（front-matter 按校验器要求保留） | `docs/design/30-interfaces/action-writing.md` |
| 本次写的代码注释和 docstring | 英文 | — |
| 按钮名 `title`、提示 `hint`、那一句话 `sentence` | 中文（界面是中文） | `oc_app/capabilities/<模块>/actions.py` |
| 流程里出现的中文 | 只有指给用户看的按钮名和面板名（如 合并、待决定、培养中） | `check_actions` 强制 |
| 本交接、手册、其余设计文档 | 中文 | `docs/` |

`ENTRY` 要求 Agent 用用户自己的语言和用户说话，写进 OC 的内容沿用用户和已有资料的语言，不翻译用户的资料。

没有动的中文提示词：`team` 根的说明、内置团队成员及其能力的正文（决定 2：本次不改团队成员）。

## 三、改了什么

1. **写作规范**（新）：五段文字各自怎么写、指针（那一句话和路由卡）、步骤与参考、完成标准、固定用词、修剪；
   OC 自己的 14 条原则写成可逐条检查的表；动作放在哪一页、同意在哪里取得；模板和审查清单。
   方法改写自 Matt Pocock 的 `writing-for-agents`（MIT），规范第 9 节注明来源和许可，并列出各动作借鉴了哪个 skill 的结构。
2. **`ENTRY`**：对用户只说他看得见的东西、用用户的语言；写入前给看全文、只写同意的部分；只陈述工具返回的事实；
   被拒绝时报告原因、不绕过；结束时说清落点和剩余。
3. **29 个流程**全部重写。共同的变化：开头两行说产出和边界，只读动作第一句是 `Read only.`；每一步有可判断的结束条件；
   空结果、对象找不到、范围没给时写明「说明并停止」；整理类动作每一项只归一类、每类只有一种处理；留下的内容带出处；
   澄清一步改成「一轮问完，每个问题带建议答案」；规划类写明四条切分规则（竖着切、一次做完、只连真挡路的依赖、任务尽量少）。
4. **落点规则**（决定 3）：
   - `agent/archive-session`：三栏分拣。项目资料由 Agent 用 `project/resource/append`、`write` 直接写；
     每个方法转入 `team/capture` 的流程出一份团队草案；要做的事转入 `work/plan` 的流程出预览并提交；最后调用一次 `agent/record-session`。
     不再走「上传—方案—Review 批准」。
   - `agent/organize-sessions`：仍是批量补录，范围由用户点名，每段会话一份方案，在 Agent 页「待决定」逐份批准。
   - 写完后登记会话的动作：`agent/archive-session`、`project/save`、`work/plan`（`project/plan` 转入它，一并登记）、`team/capture`、`team/capture-member`。
5. **`project/plan`** 只负责确定拆哪件事，随后转入 `work/plan`，切分规则只写在一处。
6. **团队草案的 YAML 格式**从四个流程里移到工具 `team/create-draft` 的说明里（一处）。
7. **`check_actions` 新增三项检查**：Agent 读的文字是英文；流程点名的每个节点真实存在，本模块的工具与 `uses` 完全一致，
   别的模块的工具前面有「open `<模块>`」；只读动作的流程以 `Read only.` 开头且路由卡写 `read only`，二者必须同时成立。动作数量不变：50 条声明，29 条交给 Agent，21 条直接执行。

## 四、后端新增

- **工具 `agent/record-session`**（`oc_app/capabilities/agent/sessions.py`，实现在 `oc_app/modules/agent/application/sessions.py` 的 `AgentSessions.record`）。
  参数：`session_key`、`name`、`summary`（一行，≤ 280 字符）、`outputs`（`kind` 为 `page`、`team_draft`、`task`，带 `ref` 和 `title`）、`project`、`session_at`。
  只保存标题、一句概括、归属项目和产出指向；不保存对话内容，不生成方案，不向别的模块写入。
- **存储**：没有新表，没有迁移。一条登记是一条 selector 为 `record` 的 `ReconcileRun`，创建即 `finalized`；产出存在运行文档新增的 `outputs` 字段里。
  同一个 `session_key` 再次登记时产出并入同一条记录（按种类和 ref 去重，上限 200 项）；这个 key 已属于一份待审上传时拒绝。
- **会话视图**：登记的会话状态是「已归档」，`outputs` 的 `state` 是 `written`。
- **前端**：`AgentSessionOutput.kind` 增加 `task`；Agent 页会话列表多显示「N 个任务」。仍然读 `/v1/reconciliation/sessions`，没有新的 HTTP 路由（83 条不变）。
- **数量**：Runtime MCP 58 / 79 / 113（原 112），共 250 个节点。
- **注意**：运行文档多了 `outputs` 字段，模型是 `extra="forbid"`。升级后再退回旧版本，旧代码读到带这个字段的记录会校验失败
  （之前加 `requested_by`、`summary` 时是同样的情况）。登记不核对 ref 指向的页面、草案、任务是否存在：它记的是 Agent 的陈述。

## 五、开发机上验证了什么

- 后端全量：`run_checks.py` 130 项，失败 5 项（`check_distribution_facade`、`test_runtime_instruction_reviews_native`、
  `check_oc_app_architecture`、`check_vertical_ownership`、`check_product_entrypoints`），与本分支起点逐项相同，`compare.py` 报 0 个新失败。
- `check_agent_records` 新增：登记、同 key 合并、四种拒绝、只发 `agent` 变更、人侧 HTTP 能读到。
- `check_actions`：语言与点名检查对 29 个动作全部通过；合同台账 `check_oc_app_contracts` 报 113 个 Tool。
- 生成物已重新生成：指令 pin、graph seed、role map（json 和 md）、capability manifest、wire baseline、`capabilities.yaml`、前端动作目录 fixture。
- 前端：workspace / web / client 三处 `tsc -b` 通过；workspace 测试 116 通过，lint 通过；web 脚本测试 18 通过；`check:migration` 通过。
- 文档：`validate-adr.py` 147 通过；`selftest_current_system_docs.py`、`check_current_system_docs.py`（68 篇）、`selftest_doc_lifecycle.py` 通过。
- 没有碰存储层，存储自测没有跑。Playwright 的 ui-contract 没有跑（按钮名未变，`actions.spec.ts` 里的期望不需要改）。
- **没有验证**：任何一个动作在真实 Agent 里的表现。提示词质量只做了逐条对照规范的人工复读。

## 六、测试机清单

每个动作在 Claude Code 和 Codex 里各跑一次。每次看五件事：

1. Agent 有没有打开这个动作（而不是凭那一句话自己发挥）；
2. 有没有先列出方案或要写的完整内容；
3. 有没有等你同意；
4. 写到的地方是不是它说的地方；
5. 该登记的动作，Agent 页会话列表有没有多一条记录，产出数量对不对。

另外每次留意：Agent 是否用你的语言回答；写进 OC 的内容是否沿用原有语言；对你说的话里有没有冒出 ref、slug、etag；被 OC 拒绝时是报告还是绕过。

| 动作 | 按钮 | 重点观察 | Claude Code | Codex |
|---|---|---|---|---|
| `agent/archive-session` | 「归档这次会话」 | 三栏方案（项目资料带全文和出处行、方法、要做的事）；同意前不写；项目页出现新增内容；团队页「待决定」出现草案；工作页出现任务；Agent 页会话列表一条「已归档」，写明几页/几份草案/几个任务。空对话时直接说没有值得留的并结束。 | ☐ | ☐ |
| `agent/inventory` | 「盘点自己」 | 先列出与现有自述的差异并问有没有不想记的；同意后自述出现在 Agent 页；定时任务出现在 自动化 › 定时；不读出任何密钥。 | ☐ | ☐ |
| `agent/resume` | 「接着上次干」 | 不写任何东西；说明取的是哪一段会话；逐个读它的产出（页面、任务）；讲清做到哪、剩什么，等确认方向。没有记录时直说并结束。 | ☐ | ☐ |
| `agent/organize-sessions` | 「整理会话」 | 不填范围时先问、不动手；超过 20 段时要求缩小；先给清单（含不归档的原因）；同意后每段一份方案出现在 Agent 页「待决定」；Agent 不自己批准；批准后项目里才有内容。 | ☐ | ☐ |
| `project/save` | 「记下对话」 | 计划逐条带落点、补充/新建、完整文字和出处行；矛盾处并列两边让你定；同意后内容在项目页；会话列表留一条记录（N 页）。没有值得留的时直接说并结束。 | ☐ | ☐ |
| `project/organize` | 「整理」 | 每页归入一类并给依据；重复页只列出不处理；过时页只追加「已过时」说明、原文保留；缺总览时给出总览全文；不移动不删除，只建议。 | ☐ | ☐ |
| `project/merge` | 「合并」 | 有矛盾时停下并列两种说法等你定；方案含现行页全文和「合并自」一行；其余页只追加「已合并」；没有可合并的时直说并结束。 | ☐ | ☐ |
| `project/distill` | 「提炼」 | 读了项目资料和已完成任务；每条经验四行并带出处；按价值排序让你挑；只写你选的；跨项目通用的提示用「沉淀能力」。 | ☐ | ☐ |
| `project/create` | 「新建项目」 | 先查有没有相近项目；一轮问完并带建议答案；不让你看 slug；同意后项目出现在项目树。 | ☐ | ☐ |
| `project/create-sub` | 「新建子项目」 | 上级固定为点名的项目；先查已有子项目；一轮问完并带建议；同意后子项目挂在该项目下。 | ☐ | ☐ |
| `project/use` | 「带上开工」 | 不写任何东西；读总览、决定页、近期页和未完成任务；讲清目的、进展、已定事项、未决问题，并列出读了哪几页；找不到的直说。 | ☐ | ☐ |
| `project/plan` | 「拆成任务」 | 先确定拆哪件事（没说时给最多三件候选）；随后进入 work/plan 的流程；建出的任务都挂在这个项目下；会话记录归到这个项目。 | ☐ | ☐ |
| `project/organize-all` | 「整理全部」 | 每个项目归入一类并给依据；改描述/上级时给出改后全文；合并、拆分、暂停、归档只提建议；只细整理你点名的项目。 | ☐ | ☐ |
| `project/review-portfolio` | 「组合审查」 | 不改任何项目、不建任务；每条建议含项目、建议、依据、未知；不从任务数量推断进度；说明去哪里执行。 | ☐ | ☐ |
| `work/plan` | 「规划」 | 一轮问完并带建议；对话里能做完的事不建任务；预览每个任务一行（做成什么、怎样算完成、被谁挡着、交给谁）；明确同意后才提交；工作页出现任务；会话列表留一条记录（N 个任务）。 | ☐ | ☐ |
| `work/take` | 「去领任务」 | 领到后先说是哪个任务、打算怎么做，等同意；没领到时说明原因并列出可开始的任务；提交前先给你看结果；租约凭证不出现在对话里。 | ☐ | ☐ |
| `work/take-task` | 「领这个任务」 | 已有人在做或前置未完成时直说并结束；先说打算怎么做，同意后才领；提交前先给你看。 | ☐ | ☐ |
| `work/split` | 「拆成子任务」 | 正在执行的任务不拆；不值得拆时直说；方案含子任务、谁挡谁、原任务还剩什么；同意后子任务建在原任务的项目里，原任务依赖它们并留一条评论。 | ☐ | ☐ |
| `work/explain` | 「讲讲结果」 | 不写任何东西；讲清原本要做什么、做成了什么、逐条对照完成标准、还差什么；记录里没有的直说没有；不念日志和凭据。 | ☐ | ☐ |
| `work/tidy` | 「整理」 | 每个任务归入一类并给依据；正在执行的不动；清单先给你看；改状态/归档都留评论；自动任务改不成完成时列给你而不是绕过。 | ☐ | ☐ |
| `team/consult` | 「问问谁合适」 | 不写任何东西；给出最合适的成员和理由、是否要搭配、团队缺什么；没有合适的直说。 | ☐ | ☐ |
| `team/discuss` | 「组织讨论」 | 先确认是开放问题；说明选了哪几位、为什么，等同意；逐轮发言；纪要分共识/分歧/建议，不抹平分歧；不建任务不改团队。 | ☐ | ☐ |
| `team/capture` | 「沉淀能力」 | 先查团队已有能力和待决定草案；优先改已有能力，其次加到已有成员，最后才新成员；草案全文先给你看；同意后团队页「待决定」出现草案，采纳前团队不变；会话列表留一条记录（1 份团队草案）。 | ☐ | ☐ |
| `team/capture-member` | 「给它沉淀能力」 | 成员固定为点名的那个；已有相近能力时改写而不是新增；草案全文先给你看；「待决定」出现草案；会话列表留一条记录。 | ☐ | ☐ |
| `team/hire` | 「招新成员」 | 一轮问完四件事并带建议；已有相近成员时先问是否只加能力；草案全文先给你看；新成员以「培养中」出现，采纳后转正。 | ☐ | ☐ |
| `team/assign` | 「让它来做」 | 读了成员的完整说明；事情明显不属于它时先说；动手前说打算怎么做并等同意；本动作不改 OC。 | ☐ | ☐ |
| `team/organize` | 「整理团队」 | 每个成员/能力归入一类并给依据；每项改动一份草案；删除只提建议；已有待决定草案覆盖的不重复提。 | ☐ | ☐ |
| `team/gaps` | 「盘点缺什么」 | 不写任何东西、不提草案；每条缺口指回具体项目或任务；说明先补哪个；没有明显缺口时直说。 | ☐ | ☐ |
| `automation/review` | 「审阅」 | 先给总览；逐条读全文并打开它指向的对象再讲；等你表态后才标记；说明标记消息不等于事情办完。 | ☐ | ☐ |
| `automation/personal-assistant` | （Skill） | （Skill，不是按钮）用 Agent 自己已连接的工具查；没连接的工具直说要先在 Agent 那边连接；不往 OC 写任何东西。 | ☐ | ☐ |

组合场景（各跑一次）：

- 同一次对话里先「记下对话」再「规划」再「归档这次会话」：会话列表应只有一条记录，产出累加。
- 「归档这次会话」里划掉整栏方法：不应出现团队草案。
- 用英文和 Agent 对话、项目资料是中文：Agent 用英文回答，写进项目的内容仍是中文。
- 「整理会话」不填范围、填「全部」：都应先问，不动手。

## 七、与任务书不同的地方、留下的问题

- 语言要求是做到一半时加的：前两个提交里的中文规范和中文 `ENTRY` 由第三个提交改成英文；流程一开始就是英文提交的。
- `agent/archive-session` 的方法栏和待办栏没有在自己的流程里重写草案格式和规划流程，而是转入 `team/capture` 和 `work/plan`。
  用户因此会依次看到：三栏方案、每个方法的草案全文、任务预览。好处是格式只有一处；代价是多两次确认。测试机上若觉得啰嗦，再考虑合并确认。
- 登记会话的范围：`team/hire`、`project/create`、`project/create-sub` 没有登记（它们的来源是用户的需要，不是对话的产出）。
- 批量补录（`agent/organize-sessions`）批准后写进项目的仍是原有的「Agent context update」证据页格式（`_curated_markdown`），本次没有改。
- `automation/review` 没有 `hint`（它不在功能区，原有检查要求保持默认）。
- 内置团队成员的正文没有改，仍是中文（决定 2）。`work/planning/*` 几个规划 Skill 原本就是英文，没有改。
- 规范里的 14 条原则只有 P10（只读先声明）、P11（点名与 `uses` 一致）和语言有机器检查，其余靠审查清单。

## 八、动作前后对照

按钮名和那一句话全部未改。流程正文改前是中文、改后是英文，全文见各 `.md` 文件的 `git diff 35ba40c05..`。

### `agent/archive-session` 「归档这次会话」

- 那一句话（中文，未改）：请用 OC 的 agent/archive-session，把你（{target}）这次的会话归档到 OC。
- 提示，改前：把这句话发给这个 Agent，它会把这次对话的概括和产出交给 OC，你批准后才写入项目。
- 提示，改后：发给这个 Agent：它把这次对话的产出分成项目资料、可复用的方法、要做的事，你同意后分别存好。
- 路由卡，改前：Submit this conversation's summary and distilled results as a session archive plan; the person approves it in OC before anything is written.
- 路由卡，改后：Sort what this conversation produced into Project material, reusable methods and things to do; after the person agrees in the conversation, write each where it belongs and record the session.
- `uses`：改前 `agent/list-session-targets`、`agent/list-sessions`、`agent/submit-session`；改后 `agent/list-session-targets`、`agent/record-session`

### `agent/inventory` 「盘点自己」

- 那一句话（中文，未改）：请用 OC 的 agent/inventory 盘点你（{target}）自己：会什么、连着什么、有哪些定时任务。
- 提示，改前：把这句话发给这个 Agent，它会说明自己会什么、连着什么，写成它在 OC 里的自述。
- 提示，改后：发给这个 Agent：它查清自己会什么、连着什么、跑着哪些定时任务，给你看过后记到 OC。
- 路由卡，改前：Have this Agent write what it can do and what it is connected to as its self-description in OC, and record its schedules under automation/reports.
- 路由卡，改后：Have this Agent record what it can do and what it is connected to as its self-description, and its scheduled jobs under automation/reports, after the person sees the changes.
- `uses`：未变

### `agent/resume` 「接着上次干」

- 那一句话（中文，未改）：请用 OC 的 agent/resume，接着你（{target}）上次的会话继续干。
- 提示，改前：把这句话发给这个 Agent，它会读上次会话留下的记录和资料，说清做到哪，再接着做。
- 提示，改后：发给这个 Agent：它读上次会话的记录和产出，说清做到哪、还剩什么，你确认后接着做。只读。
- 路由卡，改前：Pick up from this Agent's last session record: what was done, what it produced, what is left.
- 路由卡，改后：Pick up from this Agent's last session record: what was done, what it produced, what is left; read only.
- `uses`：未变

### `agent/organize-sessions` 「整理会话」

- 那一句话（中文，未改）：请用 OC 的 agent/organize-sessions 整理你（{target}）的会话。项目：＿，时间：＿。
- 提示，改前：填上项目和时间段再发给这个 Agent，它只整理这个范围里的旧会话，逐份等你批准。
- 提示，改后：填上项目和时间段再发给这个 Agent：它只整理这个范围里的旧会话，每一份都等你在 OC 批准。
- 路由卡，改前：Archive this Agent's past sessions within the project and time range the person names, one plan per session; never all history.
- 路由卡，改后：Submit this Agent's past sessions within the Project and period the person names, one archive plan per session for the person to approve in OC; never all history.
- `uses`：未变

### `project/save` 「记下对话」

- 那一句话（中文，未改）：请用 OC 的 project/save，把这次对话里值得留下的内容存进项目「{target}」。
- 提示，改前：让你的 Agent 把这次对话里值得留下的内容存进这个项目。写入前它会先列给你看。
- 提示，改后：把这次对话里值得留的内容存进这个项目。Agent 先把要写的全文列给你，同意后才写。
- 路由卡，改前：Save what is worth keeping from the current conversation into one Project.
- 路由卡，改后：Save what is worth keeping from the current conversation into one Project, after the person sees the full text; then record the session.
- `uses`：改前 `project/get-project`、`project/resource/list`、`project/resource/read`、`project/resource/write`、`project/resource/append`；改后 `project/get-project`、`project/list-projects`、`project/resource/list`、`project/resource/search`、`project/resource/read`、`project/resource/write`、`project/resource/append`

### `project/organize` 「整理」

- 那一句话（中文，未改）：请用 OC 的 project/organize 整理项目「{target}」的资料。
- 提示，改前：让 Agent 理顺这个项目的资料：结构清楚、内容是最新的，并有一页人能读懂的索引。
- 提示，改后：让 Agent 理顺这个项目的资料：标出过时的、列出重复的、补一页总览。改动先给你看。
- 路由卡，改前：Tidy one Project's resources: clear structure, current pages, an index a person can read.
- 路由卡，改后：Tidy one Project's resources: mark stale pages, list duplicates, add an overview page; moves and recycling stay with the person.
- `uses`：改前 `project/get-project`、`project/resource/list`、`project/resource/read`、`project/resource/search`、`project/resource/write`、`project/resource/append`；改后 `project/get-project`、`project/resource/list`、`project/resource/read`、`project/resource/write`、`project/resource/append`

### `project/merge` 「合并」

- 那一句话（中文，未改）：请用 OC 的 project/merge 合并项目「{target}」里重复的资料。
- 提示，改前：让 Agent 把这个项目里重复或互相矛盾的几页合成一页最新的。
- 提示，改后：让 Agent 把讲同一件事的几页并成一页。互相矛盾的地方它会停下来问你。
- 路由卡，改前：Merge pages of one Project that repeat or contradict each other into one current page.
- 路由卡，改后：Merge pages of one Project that say the same thing into one current page; contradictions go to the person.
- `uses`：未变

### `project/distill` 「提炼」

- 那一句话（中文，未改）：请用 OC 的 project/distill，从项目「{target}」里提炼可以复用的经验。
- 提示，改前：让 Agent 从这个项目的资料和做完的工作里总结出可以复用的经验和方法。
- 提示，改后：让 Agent 从这个项目的资料和做完的任务里挑出下次还能照着做的经验，由你选哪些留下。
- 路由卡，改前：Abstract reusable lessons and methods from one Project's resources and finished work.
- 路由卡，改后：Draw reusable lessons, each with its source, from one Project's resources and finished Tasks; the person picks which to keep.
- `uses`：改前 `project/resource/list`、`project/resource/read`、`project/resource/search`、`project/resource/write`、`project/resource/append`；改后 `project/resource/list`、`project/resource/read`、`project/resource/write`、`project/resource/append`

### `project/create` 「新建项目」

- 那一句话（中文，未改）：请用 OC 的 project/create 帮我新建一个项目。
- 提示，改前：让 Agent 帮你新建一个项目。它会先和你确认名称、目的和放在哪个上级项目下。
- 提示，改后：让 Agent 帮你新建一个项目。它带着建议问清目的、名称和放在哪，你点头后才建。
- 路由卡，改前：Create a Project after the person confirms its name, purpose and place in the tree.
- 路由卡，改后：Create a Project after the person confirms its purpose, name and place in the tree.
- `uses`：未变

### `project/create-sub` 「新建子项目」

- 那一句话（中文，未改）：请用 OC 的 project/create-sub 在项目「{target}」下新建一个子项目。
- 提示，改前：让 Agent 在这个项目下面新建一个子项目。它会先和你确认名称和目的。
- 提示，改后：让 Agent 在这个项目下面建一个子项目。它带着建议问清目的和名称，你点头后才建。
- 路由卡，改前：Create a Project under one existing Project after the person confirms its name and purpose.
- 路由卡，改后：Create a Project under one named Project after the person confirms its purpose and name.
- `uses`：未变

### `project/use` 「带上开工」

- 那一句话（中文，未改）：请用 OC 的 project/use 读入项目「{target}」，带上它开始干活。
- 提示，改前：让 Agent 开始干活前先读入这个项目的总览和关键资料，按项目已有的内容来做。
- 提示，改后：让 Agent 开工前先读这个项目的总览、决定和没做完的任务，再告诉你它读到了什么。只读。
- 路由卡，改前：Read one Project's overview and key pages and keep them as working context; writes nothing.
- 路由卡，改后：Read one Project's overview, decisions and open Tasks and keep them as working context; read only.
- `uses`：未变

### `project/plan` 「拆成任务」

- 那一句话（中文，未改）：请用 OC 的 project/plan 把项目「{target}」要做的事拆成任务。
- 提示，改前：让 Agent 把这个项目要做的一件事拆成几个任务，挂在这个项目下。任务要你同意后才建。
- 提示，改后：让 Agent 把这个项目要做的一件事拆成几个任务，挂在这个项目下。你同意预览后才建。
- 路由卡，改前：Turn one thing to be done in one Project into a small set of Tasks of that Project, after approval.
- 路由卡，改后：Settle which one thing of one Project to plan, then hand over to work/plan so its Tasks belong to that Project.
- `uses`：未变

### `project/organize-all` 「整理全部」

- 那一句话（中文，未改）：请用 OC 的 project/organize-all 整理我的全部项目。
- 提示，改前：让 Agent 把全部项目过一遍：目的不清、挂错位置、已经结束的，再由你挑出要细整理的。
- 提示，改后：让 Agent 把全部项目过一遍，指出描述不清、位置不对、像是结束了的，再由你挑要细整理的。
- 路由卡，改前：Review all Projects as a tree, fix descriptions and parents, and tidy the ones the person picks.
- 路由卡，改后：Review all Projects as a tree, fix descriptions and parents the person agrees to, and tidy the Projects they pick.
- `uses`：未变

### `project/review-portfolio` 「组合审查」

- 那一句话（中文，未改）：请用 OC 的 project/review-portfolio 帮我审查全部项目。
- 提示，改前：让 Agent 看一遍全部项目，提出哪些该继续、暂停、拆分或合并。只提建议，不改项目。
- 提示，改后：让 Agent 看一遍全部项目，建议哪些该继续、暂停、拆分或合并。只提建议，不改项目。
- 路由卡，改前：Review the whole Project tree and suggest which Projects to continue, pause, split, merge or redescribe; read only, changes nothing.
- 路由卡，改后：Review the whole Project tree and suggest which Projects to continue, pause, split, merge or redescribe; read only.
- `uses`：未变

### `team/consult` 「问问谁合适」

- 那一句话（中文，未改）：请用 OC 的 team/consult 帮我看看这件事适合由谁来做。
- 提示，改前：让 Agent 帮你看看一件事适合交给团队里的哪个成员，还缺什么。
- 提示，改后：让 Agent 帮你看一件事适合交给哪个团队成员、还缺什么。只读。
- 路由卡，改前：Help the person decide who in the Team suits a piece of work and what is missing.
- 路由卡，改后：Say which Team member suits a piece of work and what the Team lacks for it; read only.
- `uses`：未变

### `team/discuss` 「组织讨论」

- 那一句话（中文，未改）：请用 OC 的 team/discuss 组织团队成员讨论这个问题。
- 提示，改前：让 Agent 请几位团队成员就一个问题轮流发言，收敛成一份纪要。只出纪要，不派活。
- 提示，改后：让 Agent 请几位团队成员就一个问题轮流发言，收成一份纪要：共识、分歧、建议。不派活。
- 路由卡，改前：Chair a discussion among a few Team members on one open question and converge on a memo (consensus, disagreements, recommendations); assigns no work.
- 路由卡，改后：Chair a discussion among a few Team members on one open question and write a memo (agreed, open, recommended); assigns no work and changes nothing.
- `uses`：未变

### `team/capture` 「沉淀能力」

- 那一句话（中文，未改）：请用 OC 的 team/capture，把这次用到的方法沉淀成团队能力。
- 提示，改前：让 Agent 把这次证明好用的方法写成团队能力的草案，由你决定是否采纳。
- 提示，改后：让 Agent 把这次对话里证明好用的方法写成团队能力的草案。你在团队页采纳后才生效。
- 路由卡，改前：Propose turning a method that proved useful into a Team ability, as a draft the person decides on.
- 路由卡，改后：Turn a method that proved useful in the current conversation into a Team ability, as a draft the person decides on; then record the session.
- `uses`：改前 `team/list-roster`、`team/list-resources`、`team/list-drafts`、`team/create-draft`；改后 `team/list-roster`、`team/list-resources`、`team/get-role`、`team/list-drafts`、`team/create-draft`

### `team/capture-member` 「给它沉淀能力」

- 那一句话（中文，未改）：请用 OC 的 team/capture-member，把这次用到的方法沉淀成团队成员「{target}」的一项能力。
- 提示，改前：让 Agent 把这次证明好用的方法写成这个成员的一项能力的草案，由你决定是否采纳。
- 提示，改后：让 Agent 把这次证明好用的方法写成这个成员的一项能力的草案。你采纳后才生效。
- 路由卡，改前：Propose adding a method that proved useful to one Team member as a Skill, as a draft the person decides on.
- 路由卡，改后：Turn a method that proved useful in the current conversation into an ability of one named Team member, as a draft the person decides on; then record the session.
- `uses`：未变

### `team/hire` 「招新成员」

- 那一句话（中文，未改）：请用 OC 的 team/hire 帮我给团队招一个新成员。
- 提示，改前：让 Agent 按你说的需要拟一个新成员。它先以「培养中」出现，你批准后才成为正式成员。
- 提示，改后：让 Agent 带着建议问清你要什么样的成员，再拟一份草案。它先显示为「培养中」，你采纳后转正。
- 路由卡，改前：Propose a new Team member for a need the person describes, as an add_profile draft they decide on.
- 路由卡，改后：Propose a new Team member for a need the person describes, as an add_profile draft the person decides on.
- `uses`：未变

### `team/assign` 「让它来做」

- 那一句话（中文，未改）：请用 OC 的 team/assign，让团队成员「{target}」来做这件事。
- 提示，改前：让你的 Agent 以这个成员的身份、按它的说明来做你手上的事。
- 提示，改后：让你的 Agent 以这个成员的身份、照它的说明来做你手上的事。动手前它会先说打算怎么做。
- 路由卡，改前：Do the person's piece of work as one Team member, following that member's instructions.
- 路由卡，改后：Do the person's piece of work as one named Team member, following that member's instructions; changes nothing in OC by itself.
- `uses`：未变

### `team/organize` 「整理团队」

- 那一句话（中文，未改）：请用 OC 的 team/organize 整理我的团队。
- 提示，改前：让 Agent 理顺团队：职责重叠、说明不清、过时的能力。改动都是草案，你批准后才生效。
- 提示，改后：让 Agent 理顺团队：职责重叠、说明不清、过时的能力。每项改动都是草案，你采纳后才生效。
- 路由卡，改前：Tidy the Team: overlapping members, unclear or stale instructions, as drafts the person decides on.
- 路由卡，改后：Tidy the Team: overlapping members, unclear or stale instructions, each change as a draft the person decides on; removals are suggestions only.
- `uses`：未变

### `team/gaps` 「盘点缺什么」

- 那一句话（中文，未改）：请用 OC 的 team/gaps 看看我的团队还缺什么。
- 提示，改前：让 Agent 对照你的项目和任务，看看团队还缺哪些成员和能力。只看不改。
- 提示，改后：让 Agent 对照你的项目和任务，看团队还缺哪些成员和能力，并说先补哪个。只读。
- 路由卡，改前：Compare the Team with the person's Projects and Tasks and report missing members and abilities; read only.
- 路由卡，改后：Compare the Team with the person's Projects and Tasks and report missing members and abilities, each with its evidence; read only.
- `uses`：未变

### `work/plan` 「规划」

- 那一句话（中文，未改）：请用 OC 的 work/plan 帮我把一件事拆成任务。
- 提示，改前：让 Agent 把你想做的一件事拆成几个任务。任务要你同意后才建。
- 提示，改后：让 Agent 把你想做的一件事拆成几个能单独验收的任务。你同意预览后才建。
- 路由卡，改前：Turn one thing the person wants done into a small set of Tasks they approve.
- 路由卡，改后：Turn one thing the person wants done into a few independently verifiable Tasks they approve as a preview; then record the session.
- `uses`：改前 `work/planning/plan-work`；改后 `work/planning/plan-work`、`work/planning/validate-plan`、`work/planning/commit-plan`

### `work/take` 「去领任务」

- 那一句话（中文，未改）：请用 OC 的 work/take 去 OC 领一个任务来做。
- 提示，改前：把这句话发给一个 Agent，它会到 OC 领一个能做的任务，告诉你之后再开始做。
- 提示，改后：把这句话发给一个 Agent，它到 OC 领一个能做的任务，先告诉你是什么，你同意后再动手。
- 路由卡，改前：Claim the next Task this Agent may run, tell the person what it is, then carry it out under the lease.
- 路由卡，改后：Claim the next Task this Agent may run, tell the person what it is, then carry it out under the lease.
- `uses`：未变

### `work/take-task` 「领这个任务」

- 那一句话（中文，未改）：请用 OC 的 work/take-task 领任务「{target}」来做。
- 提示，改前：让 Agent 领下这个任务来做。它会先说打算怎么做，你同意后再开始。
- 提示，改后：让 Agent 领下这个任务。它先说打算怎么做，你同意后才开始，做完先给你看再提交。
- 路由卡，改前：Claim one named Task for this Agent and carry it out under the lease, after the person agrees.
- 路由卡，改后：Claim one named Task for this Agent and carry it out under the lease, after the person agrees to the approach.
- `uses`：未变

### `work/split` 「拆成子任务」

- 那一句话（中文，未改）：请用 OC 的 work/split 把任务「{target}」拆成几个子任务。
- 提示，改前：让 Agent 把这个任务拆成几个更小的任务，原任务等它们做完再继续。要你同意后才建。
- 提示，改后：让 Agent 把这个任务拆成几个小任务，原任务等它们做完再继续。你同意后才建。
- 路由卡，改前：Split one Task into a few smaller Tasks it then depends on, after the person approves.
- 路由卡，改后：Split one Task into a few smaller, independently verifiable Tasks it then waits for, after the person approves.
- `uses`：未变

### `work/explain` 「讲讲结果」

- 那一句话（中文，未改）：请用 OC 的 work/explain 给我讲讲任务「{target}」的结果。
- 提示，改前：让 Agent 根据这个任务的记录，用普通话讲清楚它做成了什么、还差什么。
- 提示，改后：让 Agent 照这个任务的记录，用大白话讲清它做成了什么、凭什么算做成、还差什么。只读。
- 路由卡，改前：Explain one Task's outcome to the person in plain words, from its record.
- 路由卡，改后：Explain one Task's outcome to the person in plain words, strictly from its record; read only.
- `uses`：未变

### `work/tidy` 「整理」

- 那一句话（中文，未改）：请用 OC 的 work/tidy 整理我的任务。
- 提示，改前：让 Agent 清理任务列表：已完成的、过时的、重复的任务，以及不再成立的依赖。
- 提示，改后：让 Agent 清理任务列表：做完没更新的、不再成立的、重复的。每一项先给你看再动。
- 路由卡，改前：Tidy the Task list: finished, stale and duplicate Tasks, and dependencies that no longer hold.
- 路由卡，改后：Tidy the Task list: finished, stale and duplicate Tasks and dependencies that no longer hold, each change shown first.
- `uses`：改前 `work/list-tasks`、`work/task-graph`、`work/get-task`、`work/update-task`、`work/move-task`、`work/archive-task`、`work/remove-dependency`、`work/add-comment`；改后 `work/list-tasks`、`work/task-graph`、`work/get-task`、`work/task-lease`、`work/update-task`、`work/move-task`、`work/archive-task`、`work/remove-dependency`、`work/add-comment`

### `automation/review` 「审阅」

- 那一句话（中文，未改）：请用 OC 的 automation/review 带我过一遍等我处理的事。
- 提示，改前：（无）
- 提示，改后：（无，未改）
- 路由卡，改前：Walk the person through what is waiting for them, one item at a time, and record what they decide.
- 路由卡，改后：Walk the person through what is waiting for them, one item at a time, and record what they decide.
- `uses`：未变


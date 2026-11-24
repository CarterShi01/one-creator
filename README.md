# OC 客户端：调性与 taste 优化方案（评审用）

## 实施结果（2026-11-24，分支 `feat/client-taste`）

这一节是**真实代码**跑出来的截图（不是样机），数据是仓库测试用的假数据。分支在本地，未推送、未合入 master。
交接文档 `docs/briefs/client-taste-handoff.md` 写了与方案不同的地方和测试机要在真机上看的清单。

**项目（暖白，默认）**

![项目](img/result/project.png)

**同一页，四套色调**

![项目 · 四套色调](img/result/grid-project.png)

**功能区：鼠标停在给 Agent 的动作上，下方浮出将要复制的原句；点击后变成「已复制」**

![悬停](img/result/hover.png)

![已复制](img/result/copied.png)

**窗口变窄：直接操作先只显示图标，再收进「…」；给 Agent 的动作始终带名字**

![窄窗口](img/result/narrow.png)

**外观设置（系统 › 设置 › 外观；也可以 Ctrl K 输入「色调」）**

![外观 · 暖白](img/result/appearance.png)

![外观 · 暖黑](img/result/appearance-ink.png)

**Agent**

![Agent](img/result/agent.png)

![Agent · 四套色调](img/result/grid-agent.png)

**工作（依赖图）**

![工作](img/result/work.png)

![工作 · 四套色调](img/result/grid-work.png)

**自动化 › 消息**

![消息](img/result/messages.png)

![消息 · 四套色调](img/result/grid-messages.png)

**项目未打开页面时的空状态**

![空状态](img/result/project-empty.png)

**首次启动与连接**（只改样式，文案和流程没动）

![首次启动](img/result/firstrun-choose.png)

![连接我的 OC](img/result/firstrun-remote.png)

---

以下是实施前的评审材料。


基于 master `6c12a99a2`（OC 0.5.0）的客户端代码。这个分支只有说明和图片，看完可以删除。

- 「现状」的图是用仓库自带的 UI 合同测试和假数据，从当前代码实际跑出来的。
- 「方案」的图是静态样机（HTML + CSS），**没有改动任何产品代码**。样机数据比测试假数据略丰富一点（多几条改动记录、多几条消息），为的是看清列表和时间线的样子。
- 导航、Ribbon 四个分组（New / Use / Organize / Review）、右侧待决定与改动记录、「点一下复制一句话给 Agent」这些已定的产品结构，四套方案都没有动，只改呈现方式。

## 第二轮：融合版（A 的结构 + D 的两处做法 + 暖白默认 + 色调可选）

你定了「A 为底，吸收 D」，并提出把 B 的暖白纸感作为默认色调、同时提供几种色调可选。下面是按这个决定做出来的样子，仍然是静态样机，没有改产品代码。

**默认：暖白**

![融合版 · 暖白 · 项目](img/e-paper/project.png)

和 B 的区别：只借了 B 的颜色。药丸按钮、大圆角、软阴影、大字号都没有带过来，结构和密度仍是 A。暖色只用在侧栏、工具条和右栏，正文阅读区接近纯白，避免整屏发黄。

**四套色调，同一页**

![四套色调 · 项目](img/themes-project.png)

| 色调 | 明暗 | 说明 |
|---|---|---|
| 暖白 | 浅 | 默认 |
| 冷灰 | 浅 | 第一轮的 A 原样 |
| 暖黑 | 深 | 暖白对应的深色 |
| 深海 | 深 | 品牌的深色底（章鱼图标的那个底色） |

**切换入口：系统 › 设置 › 外观**

![外观设置](img/e-paper/appearance.png)

- 四张色调卡片，点一下即时生效。
- 「跟随系统明暗」开着时，白天和夜间各选一套，系统切换时自动换。
- Ctrl K 里输入「色调」也能直接切。
- 只存在这台设备上，不影响别的设备。

**从 D 吸收的两处**

1. 每份内容标题下有一行「谁写的 · 什么时候 · 第几版 · 看历史」（上面每张图的正文区都有）。
2. 鼠标停在给 Agent 的动作上时，工具条下方浮出一行，显示将要复制的原句。它是浮层，不会把页面往下推。

![复制前看到原句](img/e-paper/project-hover.png)

**其余页面（暖白）**

![Agent](img/e-paper/agent.png)

![工作](img/e-paper/work.png)

![消息](img/e-paper/messages.png)

![首次连接](img/e-paper/firstrun.png)

**其余页面的四套色调对比**

![四套色调 · Agent](img/themes-agent.png)

![四套色调 · 消息](img/themes-messages.png)

![四套色调 · 首次连接](img/themes-firstrun.png)

---

以下是第一轮的原始评审材料。

## 一、结论

我的建议：**以方案 A（精密）为底，吸收方案 D（账本）的两处做法。**

1. A 和你 11 月 10 日选定的「沉稳精密」是同一个方向，只是把它做到位。改动主要落在 token、控件和 Ribbon 样式上，页面结构不动，成本最低。
2. D 里值得拿过来的两处：
   - 每份内容都带一行「谁写的、什么时候、第几版」。这是「看得清、留得住」最直接的证据。
   - 复制给 Agent 的那句话在点之前就能看到原文。用户知道自己要发出去的是什么。
3. B（纸本）更亲切，但「专业、可靠」的感觉最弱，而且米色暖调正是现在 AI 生成界面最常见的样子之一。
4. C（桌面原生）对 Windows 用户最熟悉，Ribbon 也最像 Word，但它把二级导航从侧栏挪到了页面顶部，结构改动最大，在 Mac 上也显得不合群。

先看四套方案在同一页（项目页）上的样子：

![四套方案总览：项目页](img/overview-project.png)

## 二、现状：为什么看起来不够专业可靠

下面每一条都能在当前截图里指出来。

![现状：项目页](img/current/project.png)

| # | 问题 | 位置 |
|---|---|---|
| 1 | **Ribbon 的图标是 Unicode 字符**（✎ ≋ ⇄ ⌫ ‖ ▶ ▣ ↺ ✓）。粗细、大小、基线各不相同，取决于系统字体；而侧栏用的是线条图标。一个界面两套图标语言，是「不专业」感最大的来源。 | `frontend/workspace/src/query/views/resource-actions.ts:115` |
| 2 | **每页顶部常驻一行「实时更新暂不可用，正在定时检查变化。」** 它占一整行，等于每一页都在提醒用户「有东西不正常」。 | `frontend/workspace/src/app/chrome/QueryCacheStatus.tsx:37` |
| 3 | **面板不撑满高度。** 内容区和右栏在半页处截断，下面露出一大片灰底，看起来像页面没加载完。 | 项目、Agent、团队页 |
| 4 | **字号和字重太多。** 全部 CSS 里有 32 种字号、10 种字重（400、500、550、580、600、620、650、680、700…）。层级靠微调堆出来，整体就显得不齐。 | `frontend/workspace/src` 与 `frontend/client/src` 的 CSS |
| 5 | **中英文混排。** Ribbon 分组名是英文（这是你定的），但右栏的 Review / Activity、按钮 Accept / Reject 也是英文，和旁边的中文按钮「看方案」并排。 | 右侧栏 |
| 6 | **还有工程师语言露在界面上。** 系统设置加载时显示大写英文「READING AUTHORITY」和「正在读取系统事实 · 不会用上次的结果填补当前未知」。 | `frontend/workspace/src/surfaces/system/system-surface.tsx:48` |
| 7 | **提醒有三种画法。** 侧栏「项目」是青色小点，「系统」是红色数字，铃铛是红色数字，Ribbon「待决定」是珊瑚色数字。 | 侧栏、顶栏、Ribbon |
| 8 | **颜色角色太多。** 灰蓝底、青色、绿色药丸、琥珀色药丸、红色、珊瑚色同屏出现；Agent 头像还各带一个随机色块。 | Agent 页 |
| 9 | **Ribbon 里 15 个按钮一样重**，没有主次。图标右上角的小青点表示「复制给 Agent」，要到右上角的图例才看得懂。 | 项目页 Ribbon |
| 10 | **原始字段直接露出。** 项目树每项下面重复一遍英文 id；详情里有「类型 goal」。 | 项目页 |
| 11 | **空状态太弱。** 「从左侧目录打开一页。」一行灰字悬在空白里。 | 项目页内容区 |
| 12 | **拉丁字体偏圆、偏宽**（Red Hat Display），和中文系统字体并排时气质不一致，标题尤其明显。 | 全局 |

第 6 条的截图：

![现状：系统设置加载中](img/current/system-loading.png)

**一个参考项目都没提到、但对你很关键的点：** Windows 上的中文字体（微软雅黑）只有常规和粗体两档。CSS 里写 500、550、600、650，中文实际只会显示成常规或粗体两种。所以中文界面的层级必须靠字号和颜色，不能靠细分字重。四套样机都按这个限制做（样机里的中文用 Noto Sans CJK 的常规和粗体渲染，和 Windows 上的情况一致）。

## 三、参考了哪些 GitHub 项目

星数为 2026-11-24 读取。每个项目都读了仓库里的原文，不是凭印象。

| 项目 | 星数 | 是什么 | 我怎么用 |
|---|---|---|---|
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | 115.7k | 一个技能 + 45 份参考手册，有专门的「Operate」模式讲工具类界面 | **主要依据。** 「强调色只用于主操作、当前选中和状态，不做装饰」「工具应该消失在任务里」 |
| [Dammyjay93/interface-design](https://github.com/Dammyjay93/interface-design) | 6.0k | 专门针对仪表盘、工具、设置页的技能 | **主要依据。** 「深度策略只选一种，不混用」「面板内边距 12–16 像是工作台，24 像是宣传册」 |
| [heydamir/unslop](https://github.com/heydamir/unslop) | 20.9k | 九步修正流程，应用界面的具体数值最全 | 行高 32/36、侧栏宽度、中性色阶、图标统一 1.5 线宽、圆角分级 |
| [emilkowalski/skills](https://github.com/emilkowalski/skills) | 59.1k | 动效与交互细节 | 「一天用上百次的操作不加动画」；按压、浮层的时长 |
| [jakubkrehel/make-interfaces-feel-better](https://github.com/jakubkrehel/make-interfaces-feel-better) | 4.2k | 19 条打磨细则 | 变化的数字用等宽数字、嵌套圆角、图标线宽随字重 |
| [vercel-labs/web-interface-guidelines](https://github.com/vercel-labs/web-interface-guidelines) | 1.2k | 约 100 条审查规则 | 当作上线前的检查清单（焦点、表单、长文本截断） |
| [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md) | 128.8k | 84 个品牌的 DESIGN.md | 只取数值做参照（Linear、Vercel、Notion、Stripe）。注意：这些文件描述的都是**官网**，不是产品界面 |
| [Nutlope/hallmark](https://github.com/Nutlope/hallmark) | 60.1k | 技能 + 浏览器检查器 | 只用「应用界面」一节：每个数据区域都要画出加载、空、出错、正常四种状态 |

看过但**没有采用**的：

- [anthropics/skills](https://github.com/anthropics/skills) 的 `frontend-design`（199.5k）：它鼓励「与众不同」和「审美冒险」，适合官网，不适合工具界面。它的文案部分可以用。
- [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill)（120.7k）：只面向公司官网。
- [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)（153.3k）：给「效率工具」推荐的是青色加橙色加带色背景，和上面几个项目的共识相反。

这些项目的共识可以概括成几句：界面外壳保持中性；只用一个强调色；分隔主要靠 1px 细线，阴影只给浮层；字重不超过 600；圆角分三级；常用操作不加动画。

**没有一个项目讲中文排版**（字体栈、行高、中英混排）。这部分只能自己定。

## 四、四套方案

| | A · 精密 | B · 纸本 | C · 桌面原生 | D · 账本 |
|---|---|---|---|---|
| 一句话 | 中性灰、细线、一个青色，信息紧凑 | 暖白纸感，大字号，留白多 | Windows 11 / Office 的样子 | 深色侧栏，白色「账页」，记录感 |
| 接近谁 | Linear、Vercel | Notion | Word、新版 Outlook | Stripe 后台 |
| 正文字号 | 13px | 14px（阅读 15.5px） | 13.5px | 13px |
| Ribbon | 一行 44px 的命令条。给 Agent 的动作全部可见，次要的直接操作收进「更多」 | 一行大按钮，图标在上文字在下 | Office 式：给 Agent 的动作是大按钮，直接操作是小按钮叠三行 | 分页式：四个分组是标签，一次只展开一组，下方直接显示要复制的那句话 |
| 状态 | 小圆点 + 文字 | 柔和药丸 | 方形色块标签 | 方形色块标签 |
| 分隔 | 只用细线 | 留白和底色 | 卡片 + 轻阴影 | 白卡片浮在灰底上 |
| 强在哪 | 克制、整齐、信息密度高 | 亲切、适合长文阅读 | Windows 用户零学习成本 | 「可靠」感最强，像在看正式记录 |
| 弱在哪 | 做得不精会显得平淡 | 最不「专业」；占屏幕多 | 改动最大；Mac 上不合群 | 分页式 Ribbon 要多点一下；深色侧栏在暗色模式下要另外处理 |
| 改造量 | **小**：token、控件、Ribbon 样式、图标 | 小到中 | **大**：导航改成窄栏，二级导航移到页内，Ribbon 组件重写，相关测试要改 | 中：侧栏主题、Ribbon 改成标签式、面板改为分离卡片 |

### Ribbon 与「复制一句话」的交互

A：悬停显示将要复制的句子。

![A Ribbon](img/a/project-hover.png)

B：点击后的提示。

![B Ribbon](img/b/project-hover.png)

C：Office 式大小按钮，右侧有图例。

![C Ribbon](img/c/project-hover.png)

D：句子常驻显示在 Ribbon 下方，点之前就能看到。

![D Ribbon](img/d/project-hover.png)

## 五、五个典型页面

每页先放现状，再放四套方案。点开图片可以看原始大小。

### 1. 项目

现状：

![现状](img/current/project.png)

A · 精密：

![A](img/a/project.png)

B · 纸本：

![B](img/b/project.png)

C · 桌面原生：

![C](img/c/project.png)

D · 账本：

![D](img/d/project.png)

### 2. Agent

现状：

![现状](img/current/agent.png)

四套并排：

![总览](img/overview-agent.png)

A：

![A](img/a/agent.png)

B：

![B](img/b/agent.png)

C：

![C](img/c/agent.png)

D：

![D](img/d/agent.png)

### 3. 工作（任务详情）

现状：

![现状](img/current/work.png)

四套并排：

![总览](img/overview-work.png)

A：

![A](img/a/work.png)

B：

![B](img/b/work.png)

C：

![C](img/c/work.png)

D：

![D](img/d/work.png)

样机里多了一块「Claude Code 在等你回答」。现状只在标题旁有一个「等你回答」的标签，用户要自己去找问题是什么。这是我加的建议，不是现有功能的照搬。

### 4. 自动化 › 消息

现状：

![现状](img/current/messages.png)

四套并排：

![总览](img/overview-messages.png)

A：

![A](img/a/messages.png)

B：

![B](img/b/messages.png)

C：

![C](img/c/messages.png)

D：

![D](img/d/messages.png)

样机把选中的消息在右侧展开，并列出它的来源。现状是单列列表。这也是我加的建议。

### 5. 首次启动：连接第一个 Agent

现状：

![现状](img/current/firstrun.png)

四套并排：

![总览](img/overview-firstrun.png)

A：

![A](img/a/firstrun.png)

B：

![B](img/b/firstrun.png)

C：

![C](img/c/firstrun.png)

D：

![D](img/d/firstrun.png)

这一页四套方案都做了同一件事：把现状里的三段说明文字改成 1、2、3 三步，把两段灰色长说明换成底部三条短承诺（资料只在这台电脑上、只有你同意过的 Agent 能连、想在别的设备上用）。

## 六、不管选哪套都该做的修正

这些和风格无关，可以先做。

1. Ribbon 换成一套真正的图标（样机用的是 Lucide，ISC 许可，可以本地打包），线宽统一 1.5。
2. 「实时更新暂不可用」从整行横幅改成顶栏里的一个小状态（正常时显示「已同步 · 时间」）。
3. 面板撑满窗口高度。
4. 字号收敛到 5 到 6 档，字重只留常规和粗体两档。
5. 提醒只用一种画法：数字徽标。
6. 状态色只留三种含义：正常、需要你、出错。Agent 头像不用随机色。
7. 清掉界面上的大写英文和工程师用语（如 READING AUTHORITY）。
8. 每份内容标出「谁写的、什么时候、第几版」。
9. 项目树去掉重复的英文 id，详情去掉「类型 goal」这类原始字段。

## 七、需要你定的

1. **选哪一套**，或者按我建议的「A 为底 + D 的两处」。
2. **右栏和按钮的英文要不要改成中文。** Ribbon 分组名 New / Use / Organize / Review 是你定的，样机保留了。但右栏的 Review / Activity 和按钮 Accept / Reject，样机里我改成了「等你决定 / 改动记录 / 同意 / 拒绝」。如果你希望它们也保持英文，告诉我。
3. **拉丁字体换不换。** 现在是 Red Hat Display / Text。A 用 Inter，D 用 IBM Plex Sans，C 用系统字体。换字体要同步改官网和品牌校验脚本。
4. **A 里把次要操作收进「更多」是否可以接受。** 这样一行放得下，但「移动、回收、暂停、继续、归档」要多点一下。
5. **「等你回答」提示块和消息的右侧展开**（第五节里标注的两处）要不要做。它们超出了纯视觉调整。

## 八、说明

- 样机只做了浅色。暗色模式没有画，选定方向后再补。
- 样机里的中文字体是 Noto Sans CJK，实际在 Windows 上是微软雅黑、Mac 上是苹方，字形会略有不同。
- 样机没有做 900px 窄窗口、键盘焦点、加载和出错状态。
- 样机源码在 `mock-src/`（`build.mjs` 生成页面，`css/a.css` 到 `d.css` 是四套样式），实现时可以直接对照数值。

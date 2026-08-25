---
title: "OC-CC Token Guard 项目说明书"
notion_id: "35e08ef2-b670-8085-ab2c-dd3a0cccb352"
source_url: "https://app.notion.com/p/OC-CC-Token-Guard-35e08ef2b6708085ab2cdd3a0cccb352"
created: "2026-05-12"
last_edited: "2026-05-12"
imported: "2026-06-08"
tags: [imported-notion, "ourcause/OurCause--产品类"]
status: material
---

# OC-CC Token Guard 项目说明书
---
# 1. 项目一句话定位
**CC Token Guard 是一款本地优先的 Claude Code Token 安全压缩工具。**
它通过官方支持的 Plugin / Hooks / MCP 等方式接入 Claude Code，在不修改 Claude Code 本体、不劫持 API、不上传用户代码的前提下，对低风险、高噪声的上下文内容进行本地压缩、清洗、归档和可视化，帮助开发者在尽量不影响 Claude 编码能力的情况下，减少不必要的 Token 消耗。
---
## 2. 项目初衷
Claude Code 已经成为很多开发者的重要编程助手，但在真实项目开发中，Token 消耗存在明显浪费：
- 测试日志、构建日志、依赖安装日志经常非常长；
- 重复 warning、重复 stack trace、重复文件内容会反复进入上下文；
- 大 JSON、大 log、大 diff、大 generated file 会快速撑爆上下文；
- 长时间开发时，Claude Code 的上下文会不断膨胀，成本变得不可控；
- 很多省流技巧散落在开源项目、博客、个人经验中，没有形成一个简单可靠的本地产品。
这个项目的目标不是“强行压缩一切”，而是把这些分散的省流经验产品化，做成一个开发者可以傻瓜式使用的本地工具。
---
## 3. 核心目标
### 3.1 产品目标
做一款像 cc-switch 一样简单好用的本地工具：
```
下载安装 → 打开客户端 → 自动检测 Claude Code → 一键启用 → 照常使用 claude
```
用户不需要理解 Hooks、MCP、Plugin、tokenizer、AST、日志压缩规则，也不需要手动改复杂配置。
---
### 3.2 技术目标
通过正规、透明、可审计的方式接入 Claude Code：
- 使用 Claude Code 官方 Plugin 作为接入层；
- 使用 Hooks 拦截部分工具调用结果；
- 使用 MCP 提供辅助工具，例如展开原文、智能读取、压缩报告；
- 使用本地 daemon / binary 执行核心压缩逻辑；
- 所有原文和压缩记录保存在本地；
- 提供 Dashboard 展示每次压缩行为和节省效果；
- 用户可以随时一键关闭、查看原文、禁用某条规则。
---
### 3.3 商业化目标
这个项目的商业化机会不在于“压得最狠”，而在于：
> **安全、透明、可回滚、不让 Claude 变笨。**
开发者愿意为省钱付费，但前提是这个工具不能破坏 Claude Code 的工作质量，不能让 AI 失去关键上下文，也不能让用户怀疑工具在偷偷改东西。
因此，第一阶段要先做低风险、高确定性的省流能力，用稳定体验建立信任。
---
## 4. 核心原则
## 4.1 宁愿少省一点，也不能让 Claude 变笨
这是项目第一原则。
Claude Code 做代码任务时需要上下文，包括代码、路径、依赖关系、错误日志、命令输出、测试结果等。如果为了省 Token 过度压缩上下文，Claude 可能会：
- 找不到真实文件路径；
- 错误理解项目结构；
- 修改无关文件；
- 漏掉关键错误；
- 陷入重复尝试；
- 最终导致用户觉得“省了钱，但活没干成”。
所以本项目默认采用保守策略：
**只压缩低风险内容；对关键内容保留原文；在不确定时自动回退。**
---
## 4.2 透明接口 + 本地闭源核心 + 可审计行为日志 + 一键关闭 / 展开原文
这是项目的产品信任原则。
用户不一定需要知道内部算法如何实现，但必须知道：
- 工具什么时候介入了；
- 压缩了什么；
- 保留了什么；
- 原始内容在哪里；
- 节省了多少 estimated tokens；
- 是否可以展开原文；
- 是否可以关闭某条规则；
- 是否可以完全关闭工具。
核心实现可以作为本地闭源 binary / daemon 存在，但行为必须透明、可审计、可回滚。
---
## 4.3 Local-first
第一阶段坚持本地优先：
- 不上传用户代码；
- 不上传命令输出；
- 不上传日志；
- 不依赖云端压缩服务；
- 原始内容保存在本机；
- 用户可以清理本地缓存和审计日志。
这样可以降低隐私风险、合规风险和用户信任成本。
---
## 4.4 不做黑盒代理
第一阶段不走透明 API Proxy 路线。
不做：
- 不劫持 Anthropic API key；
- 不修改 Claude Code 二进制；
- 不逆向 Claude Code；
- 不偷偷代理所有 API 请求；
- 不替换用户模型；
- 不上传用户项目内容。
推荐路线是：
```
本地客户端 + Claude Code Plugin + Hooks + MCP + 本地 daemon
```
---
# 5. 产品形态
## 5.1 用户看到的产品
用户看到的是一个本地客户端，可以是：
- macOS 菜单栏 App；
- Windows 桌面 App；
- Linux CLI / AppImage；
- 也可以先从 CLI 安装器开始。
用户主要操作包括：
- 一键启用；
- 一键关闭；
- 查看当前 session 节省效果；
- 查看每次工具调用的压缩详情；
- 展开原文；
- 关闭某条压缩规则；
- 查看项目级历史统计；
- 清理本地缓存。
---
## 5.2 Claude Code 侧接入方式
Claude Code 侧通过官方 Plugin 接入。
Plugin 内部包含：
```
Claude Code Plugin
├── Hooks
│   ├── PostToolUse: 压缩 Bash / Read / 部分工具输出
│   ├── PreToolUse: 判断是否需要关闭压缩或进入保守模式
│   └── SessionEnd: 写入会话统计
│
├── MCP Server
│   ├── expand_original
│   ├── smart_log_summary
│   ├── savings_report
│   └── smart_read later
│
└── Slash Commands / Skills
    ├── /token-guard-report
    ├── /token-guard-off
    └── /token-guard-expand
```
---
## 5.3 本地核心
核心逻辑放在本地 daemon / binary 中。
```
Local Daemon
├── 压缩规则引擎
├── 日志分类器
├── JSON 摘要器
├── warning 去重器
├── 测试日志分析器
├── 原文归档系统
├── estimated token 估算器
├── 压缩行为审计日志
├── fallback 策略
└── Dashboard 数据接口
```
这样既能保护核心实现，又能保持行为透明。
---
# 6. 推荐技术架构
```
用户
│
│ 下载安装 / 打开客户端
▼
CC Token Guard Client
│
├── 自动检测 Claude Code
├── 自动安装 Claude Code Plugin
├── 启动本地 daemon
├── 提供 Dashboard
├── 提供规则开关
└── 管理本地缓存 / 审计日志
│
▼
Claude Code Plugin
│
├── Hooks 接入工具调用生命周期
├── MCP 提供辅助工具
└── Slash Commands 提供手动操作入口
│
▼
Local Daemon
│
├── 接收工具原始输出
├── 判断是否可以安全压缩
├── 生成压缩版本
├── 保存原文
├── 写入审计日志
└── 返回压缩后的工具输出
│
▼
Claude Code
│
└── 继续执行原本的开发任务
```
---
# 7. 用户使用全流程
## 7.1 普通用户流程
目标是傻瓜式使用。
```
Step 1：下载 CC Token Guard

Step 2：打开客户端

Step 3：客户端自动检测：
- Claude Code 是否已安装
- Claude Code 配置目录是否存在
- 当前系统是否支持
- 本地 daemon 是否可以启动

Step 4：用户点击 Enable

Step 5：客户端自动完成：
- 安装 Claude Code Plugin
- 写入必要配置
- 启动本地 daemon
- 开启 Safe Mode
- 初始化本地审计目录

Step 6：用户照常使用 Claude Code：
claude

Step 7：开发过程中自动压缩低风险输出

Step 8：用户在 Dashboard 查看：
- 本次会话节省了多少 estimated tokens
- 哪些工具调用被压缩
- 每次压缩前后对比
- 原文查看入口
- 规则命中情况

Step 9：如果出现怀疑或问题，用户可以：
- 展开原文
- 禁用某条规则
- 临时关闭压缩
- 完全卸载插件
```
---
## 7.2 用户理想体验
用户打开客户端后看到：
```
✅ Claude Code detected
✅ Token Guard plugin installed
✅ Local compression engine running
✅ Safe Mode enabled

You can now use Claude Code as usual.
```
用户不需要知道内部发生了什么，只需要继续使用 Claude Code。
---
## 7.3 高级用户流程
高级用户可以配置模式：
```
Safe Mode
- 默认模式
- 只压缩低风险工具输出
- 适合大多数用户

Balanced Mode
- 增加大 JSON、大文件摘要
- 对中大型项目更有效

Aggressive Mode
- 实验模式
- 压缩更多上下文
- 默认不推荐
```
可以配置规则：
```
Bash output compression: on/off
Test log compression: on/off
Install log cleanup: on/off
Repeated warning dedup: on/off
Large JSON summarization: on/off
Large file summary: on/off
Git diff summary: preview only / off
```
可以配置项目级策略：
```
Never compress:
- src/payment/
- src/auth/
- *.sql
- migration files
- security config
- files about to be edited
```
---
# 8. 第一期功能范围
第一期只做低风险、高确定性的功能。
## 8.1 一期功能总表
| 功能 | 压缩对象 | 技术手段 | 对不同项目的压缩效果 | 需要注意的点 | 小项目效果 | 中项目效果 | 大项目效果 | 语言要求 | 难度 |
| Bash 输出压缩 | test、build、lint、install log | PostToolUse 拦截 Bash 输出，保留关键结果，压缩噪声 | 对所有项目有效，日志越多越明显 | 失败日志不能压太狠，必须保留 exit code、错误、路径、行号 | 中 | 高 | 很高 | 无 | 低 |
| 测试日志压缩 | pytest、npm test、go test、cargo test 等 | 成功测试摘要化，失败测试保留关键错误 | 测试越多越有效 | 失败 case、assert diff、stack trace 必须保留 | 中 | 高 | 高 | 无 | 低到中 |
| 构建日志压缩 | build、compile、bundle 输出 | 清理重复进度、重复 warning、无效噪声 | 中大型项目明显 | 编译错误、依赖错误、版本错误必须保留 | 中 | 高 | 高 | 无 | 低 |
| 依赖安装日志清洗 | npm install、pip install、go mod、cargo build | 删除下载进度、重复信息，保留冲突和错误 | 对前端/后端项目都明显 | peer dependency、版本冲突、权限错误不能删 | 中 | 高 | 高 | 无 | 低 |
| 重复 warning 去重 | deprecation、lint warning、重复 stack | fingerprint 去重，展示 count 和样例 | warning 多的项目收益高 | 不同文件/行号的 warning 不能误合并 | 中 | 高 | 高 | 无 | 低 |
| 大 JSON 压缩 | API response、日志 JSON、配置 dump | 生成 schema、top-level keys、sample、error fields | 后端/API/数据项目明显 | 用户要求 full JSON 时必须跳过压缩 | 中 | 高 | 很高 | 无 | 中 |
| 大文件读取保护 | lock file、generated file、minified file、大 log | 超过阈值时先给摘要、头尾片段、结构信息 | 大项目收益明显 | Claude 即将编辑的文件必须 full read | 低 | 中 | 高 | 部分有 | 中 |
| Generated file 识别 | dist、build、minified、snapshot、lock | 路径规则 + 文件体积 + 内容模式判断 | 大项目明显 | 误判源码很危险，第一期只做保守策略 | 低 | 中 | 高 | 无 | 中 |
| 原文归档 | 所有被压缩内容 | 本地保存 raw output，压缩输出带 original id | 不直接省流，但建立信任 | 必须本地保存，可清理，可展开 | 高 | 高 | 高 | 无 | 中 |
| Dashboard 统计 | session、tool call、project | 估算 original tokens、compressed tokens、saved tokens | 所有项目都需要 | 必须标注 estimated，不假装是真实账单 | 高 | 高 | 高 | 无 | 中 |
| 一键关闭 / 规则关闭 | 全局或单规则 | 客户端 toggle + plugin 配置同步 | 所有项目都需要 | 关闭后必须真正不介入 | 高 | 高 | 高 | 无 | 低到中 |
---
## 8.2 一期最小 MVP
第一期最小可行版本只做这些：
```
MVP v0.1

1. 本地客户端 / CLI 安装器
   - 检测 Claude Code
   - 安装 Plugin
   - 启动 local daemon
   - 支持 enable / disable

2. Hook 接入
   - PostToolUse: Bash
   - PostToolUse: Read，只处理大 JSON / 大 log / generated file
   - SessionEnd: 写 session summary

3. 压缩规则
   - Bash 输出压缩
   - 测试日志压缩
   - 构建日志压缩
   - 依赖安装日志压缩
   - 重复 warning 去重
   - 大 JSON 摘要

4. 安全能力
   - 原文归档
   - 一键展开原文
   - 一键关闭压缩
   - 单规则关闭
   - Safe Mode 默认开启

5. 统计能力
   - 当前会话 estimated token savings
   - 每次工具调用压缩前后对比
   - 规则命中统计
   - 项目级历史统计
```
---
# 9. 一期明确不做的事情
第一期不要做这些：
| 不做 | 原因 |
| 全局上下文脱水 | 容易让 Claude 丢失关键上下文 |
| 透明 API Proxy | 合规、隐私、信任风险较高 |
| 自动替换所有 Read/Grep | Claude 可能失去真实代码视野 |
| 全项目向量索引常驻扫描 | 本地性能风险高 |
| 强 AST 改写 | 误伤源码理解的风险高 |
| 自动 compact 历史上下文 | 对长会话有用，但信息损失风险大 |
| 激进 diff 压缩 | diff 是高敏感内容，不能乱压 |
| 上传云端处理 | 第一阶段坚持 local-first |
---
# 10. 压缩统计可视化设计
压缩统计是这个产品的信任核心。
用户必须能清楚看到：
- 本次会话原始 estimated tokens；
- 压缩后 estimated tokens；
- 节省 estimated tokens；
- 节省比例；
- 哪些规则贡献最大；
- 哪些工具调用被压缩；
- 原始内容能否查看；
- 是否发生 fallback；
- 是否有用户手动关闭规则。
---
## 10.1 当前会话视图
```
Current Session

Original estimated tokens:      128,400
Compressed estimated tokens:     91,200
Saved estimated tokens:          37,200
Estimated reduction:             28.9%

Top savings:
1. Bash output compression        18,400 tokens
2. Test log compression            8,900 tokens
3. Large JSON summary              6,300 tokens
4. Repeated warning dedup          3,600 tokens
```
注意：这里必须使用 **estimated tokens**，不要写成真实账单节省。
因为 Claude Code 自身可能存在 prompt caching、内部压缩、模型侧缓存等机制，第三方工具只能估算进入上下文前减少了多少文本。
---
## 10.2 每次工具调用视图
| Time | Tool | Rule | Original | Compressed | Saved | Action |
| 14:03 | Bash | test-log-safe-summary | 18,200 | 4,900 | 73% | View original |
| 14:05 | Bash | install-log-cleanup | 9,100 | 1,200 | 87% | View original |
| 14:08 | Read | large-json-summary | 22,000 | 5,600 | 75% | Expand full |
| 14:12 | Bash | warning-dedup | 7,800 | 2,100 | 73% | View original |
---
## 10.3 安全状态视图
```
Compression Safety

Safe compressed:
- Bash install logs
- Passing test logs
- Repeated warnings
- Large JSON samples

Conservative mode:
- Failing tests
- Git diff
- Large source files

Skipped compression:
- File about to be edited
- User requested full output
- Repeated failure detected
- Sensitive path matched project policy
```
---
## 10.4 项目级统计视图
```
Project Savings: my-repo

Last 7 days:
- Sessions: 42
- Estimated tokens reduced: 2.8M
- Average reduction: 24.7%
- Top noisy command: npm test
- Top noisy file type: JSON
- Compression disabled manually: 3 times
- Fallback triggered: 12 times
```
---
# 11. 安全策略设计
## 11.1 默认 Safe Mode
第一期默认启用 Safe Mode。
Safe Mode 只压缩：
```
低风险内容：
- 通过的测试日志
- 依赖安装进度
- 重复 warning
- 构建过程噪声
- 大 JSON 样本
- generated file / lock file 摘要
```
---
## 11.2 默认不压缩或保守处理
以下内容默认不压缩，或者只生成辅助摘要，不替换原文：
```
高风险内容：
- Claude 即将编辑的源码文件
- failing test 的核心错误块
- assert diff
- stack trace 首次出现位置
- git diff
- migration files
- auth/payment/security 相关文件
- 用户明确要求 full output 的内容
```
---
## 11.3 自动 fallback 条件
当出现以下情况，自动回退到原文或关闭压缩：
```
Fallback triggers:
- 同一个任务连续失败
- Claude 明确要求查看 full output
- 用户点击 expand original
- 工具检测到高风险路径
- 输出中包含未知错误格式
- 压缩后内容过短，可能丢失上下文
- 即将进入文件编辑阶段
```
---
# 12. 核心护城河
这个项目的核心护城河不是单个压缩算法，而是完整的安全压缩体系：
```
1. 正规接入
   - Plugin / Hooks / MCP

2. 本地处理
   - local-first
   - 不上传代码

3. 安全压缩
   - 低风险内容优先
   - 高风险内容保守

4. 可审计
   - 每次压缩都有日志
   - 用户可查看原文

5. 可回滚
   - 一键关闭
   - 单规则关闭
   - 自动 fallback

6. 可视化
   - 让省流价值显性化

7. 不让 Claude 变笨
   - 保住开发效果优先于极限压缩
```
---
# 13. 产品阶段规划
## Phase 0：技术验证
目标：证明可以通过 Plugin / Hooks 正规接入 Claude Code，并安全替换部分工具输出。
任务：
```
- 创建最小 Claude Code Plugin
- 接入 PostToolUse for Bash
- 将 Bash 输出发送给本地 daemon
- daemon 返回压缩输出
- 保存原始输出到本地
- 生成一次简单 savings 记录
```
验收标准：
```
- 用户可以正常运行 Claude Code
- Bash 输出可以被压缩
- Claude 能看到压缩后的输出
- 原文可以在本地找到
- 可以关闭插件恢复原状
```
---
## Phase 1：MVP
目标：做出可以给早期用户试用的本地产品。
功能：
```
- 本地客户端 / CLI 安装器
- 自动检测 Claude Code
- 一键安装 Plugin
- Bash 输出压缩
- 测试日志压缩
- 构建日志压缩
- install log 清洗
- warning 去重
- 大 JSON 摘要
- 原文归档
- 一键展开原文
- 一键关闭
- Session savings dashboard
```
验收标准：
```
- 普通用户可以 3 步启用
- 不需要手动理解 Hooks / MCP
- 至少在 3 类项目中稳定工作：
  - 小型 Node/Python 项目
  - 中型后端项目
  - 大型前端或 monorepo 项目
- 默认 Safe Mode 不明显影响 Claude 的编码质量
- Dashboard 能展示每次压缩记录
```
---
## Phase 2：增强能力
目标：扩大省流范围，但继续保持保守策略。
可能功能：
```
- 大文件摘要
- generated file 识别
- diff preview summary
- smart_read MCP tool
- 项目级规则配置
- 路径级 never-compress policy
- 更好的 token 估算
- 历史 session 分析
- 噪声命令排行榜
```
---
## Phase 3：高级能力
目标：进入更深层的上下文优化，但必须以评估体系为前提。
可能功能：
```
- AST skeleton
- 代码符号索引
- 局部向量索引
- 重复文件读取检测
- stale context 检测
- 长会话 compact 辅助
- 团队级 savings 报表
- 企业版本地部署
```
---
# 14. 质量评估标准
这个项目不能只看“省了多少 Token”，还必须看“有没有影响 Claude 的效果”。
至少需要评估：
```
1. 压缩率
   - original estimated tokens
   - compressed estimated tokens
   - saved estimated tokens
   - reduction percentage

2. 任务成功率
   - Claude 是否完成任务
   - 是否需要更多轮次修正
   - 是否引入错误修改

3. 回退率
   - fallback 触发次数
   - 用户手动展开原文次数
   - 用户关闭规则次数

4. 性能
   - daemon CPU 使用率
   - 内存占用
   - 单次压缩耗时
   - 是否影响终端流畅度

5. 信任指标
   - 用户是否查看原文
   - 用户是否关闭工具
   - 用户是否认为压缩结果可理解
```
---
# 15. 关键风险与应对
| 风险 | 描述 | 应对 |
| Claude 变笨 | 压缩过度导致上下文不足 | Safe Mode 默认、关键内容不压缩、自动 fallback |
| 用户不信任 | 用户怀疑工具偷偷改内容 | Dashboard、审计日志、查看原文、一键关闭 |
| 本地性能差 | daemon 扫描/压缩占用 CPU | 第一阶段不做全量索引，只做被动工具输出压缩 |
| 官方能力覆盖 | Claude Code 未来可能原生压缩 | 本项目定位为可视化、安全策略、项目级审计和本地控制层 |
| 合规风险 | 代理 API 或处理隐私代码 | 不做 API proxy，local-first，不上传代码 |
| 核心实现被抄 | Plugin 配置可见 | 核心算法放本地 binary，接口透明，内部闭源 |
| 压缩统计不准确 | 无法得到真实账单 token | 明确标注 estimated tokens，避免夸大宣传 |
---
# 16. 第一阶段成功标准
第一期不是追求极限省流，而是证明三件事：
```
1. 用户可以极其简单地启用
   - 下载
   - 打开
   - 一键启用
   - 照常使用 Claude Code

2. 工具可以稳定、安全地省流
   - Bash/test/build/log/JSON 等低风险场景有效
   - 不明显影响 Claude Code 完成任务

3. 用户能看见价值并建立信任
   - Dashboard 清楚展示 savings
   - 每次压缩都能审计
   - 原文随时可展开
   - 工具随时可关闭
```
如果这三点成立，项目就有继续向 AST、索引、长会话优化扩展的基础。
---
# 17. 项目最终愿景
CC Token Guard 最终不是一个单纯的“省 Token 工具”，而是一个 Claude Code 的本地上下文安全层。
它帮助开发者解决三个问题：
```
1. 成本问题
   - 减少低价值 token 浪费

2. 可控问题
   - 用户知道上下文是如何被处理的

3. 质量问题
   - 在不牺牲 Claude 编码能力的前提下优化上下文
```
长期来看，它可以成为 Claude Code 周边生态中的基础设施型工具：
```
Claude Code 原生负责智能编程；
CC Token Guard 负责本地上下文卫生、压缩、安全和可视化。
```
第一阶段的核心不是“压得最多”，而是建立一个开发者愿意长期打开的工具：
> **安静、可靠、透明、省钱，但绝不添乱。**


###################
 V.1.0.0
1. GPT prompt：请你就把项目立项书里面的核心（介绍核心背景和功能），以及开发计划书（我理解可以根据优先级排序，并且根据依赖关系拆解成中等任务的树形，每个节点是一个中等任务）给我。
语言以相对简化的方式输出给我，不要说废话，语言组织要高效。我会把他作为claude code的第一版提示，后续我和他完成交互即可
```javascript
You are the founding engineer for a new local-first Claude Code developer tool.

Project name:
CC Token Guard

Project core idea:
Claude Code is powerful, but real development sessions often waste a lot of tokens on noisy tool outputs, such as long Bash logs, test logs, build logs, install logs, repeated warnings, and large JSON outputs.

CC Token Guard aims to become a local-first token safety and compression layer for Claude Code.

The goal is not to compress everything aggressively. The goal is to safely reduce low-value token waste without making Claude Code less capable.

Core principle:
Prefer safety over maximum compression.

The product should never make Claude Code “dumber” by removing critical context.

Product positioning:
CC Token Guard should feel like a simple local client / CLI tool.

User flow:
1. User installs CC Token Guard.
2. User enables it.
3. User continues using Claude Code normally.
4. CC Token Guard safely compresses low-risk noisy outputs.
5. User can see estimated token savings, audit logs, and original outputs.
6. User can disable it at any time.

Recommended technical direction:
- User-facing layer: CLI installer first, desktop client later.
- Claude Code integration: official Claude Code Plugin and Hooks.
- Main integration point: PostToolUse hook, especially for Bash output.
- Core engine: local daemon or local binary.
- Visibility: local dashboard later.
- Storage: local original-output archive and audit logs.
- No cloud processing in v1.
- No API proxy in v1.
- No Claude Code binary modification.
- No API key hijacking.
- No aggressive AST compression in v1.
- No full-project vector index in v1.

V1 Lite scope:
Build a safe, usable first version with:

1. Claude Code integration
   - Minimal plugin/hook structure.
   - PostToolUse hook for Bash output.
   - Local fixture tests for hook input/output.

2. Safe output compression
   - Bash output compression.
   - Test log compression.
   - Build log compression.
   - Install log cleanup.
   - Repeated warning deduplication.
   - Large JSON summary.

3. Trust and safety
   - Original output archive.
   - Audit log for every compression.
   - Estimated token savings.
   - One-click disable.
   - Ability to view original output.
   - Conservative fallback when unsure.

4. User operation
   - CLI commands:
     - install
     - enable
     - disable
     - uninstall
     - status
     - doctor

5. Visibility
   - Local dashboard can be built after CLI and core compression work.
   - Dashboard should show:
     - current session estimated savings
     - per-tool compression records
     - original vs compressed size
     - rule hit count
     - fallback events
     - view original output

Development plan:
Please use the following task tree as the project roadmap. Each node is a medium-sized task. Do not try to implement everything at once.

Task Tree:

0. Project Bootstrap
   0.1 Create basic repository structure.
   0.2 Create README.md.
   0.3 Create CLAUDE.md with project rules.
   0.4 Create docs/project-brief.md.
   0.5 Create docs/architecture.md.
   0.6 Create docs/roadmap.md.
   0.7 Create docs/progress.md.
   0.8 Do not implement product code in this step.

1. Claude Code Hook PoC
   1.1 Create minimal Claude Code plugin/hook folder.
   1.2 Create PostToolUse hook script.
   1.3 Make the hook read JSON input from stdin.
   1.4 Detect Bash tool output.
   1.5 Return updatedToolOutput with mock compressed content.
   1.6 Add fixture input/output files.
   1.7 Add a local test command for the hook.

2. Local Compression Core
   2.1 Define compressor input/output format.
   2.2 Create mock compressor module.
   2.3 Add Bash output length threshold.
   2.4 Add safe passthrough when output is short.
   2.5 Add basic compression result metadata:
       - original size
       - compressed size
       - estimated saved tokens
       - rule name
       - fallback reason

3. Safe Bash/Test/Build Log Compression
   3.1 Implement generic Bash output compressor.
   3.2 Implement successful test log summary.
   3.3 Implement failing test conservative summary.
   3.4 Implement build log cleanup.
   3.5 Implement install log cleanup.
   3.6 Preserve critical information:
       - exit code
       - error message
       - file path
       - line number
       - stack trace
       - assertion diff
       - final summary

4. Warning Deduplication
   4.1 Detect repeated warning blocks.
   4.2 Group warnings by fingerprint.
   4.3 Preserve representative examples.
   4.4 Show count of repeated warnings.
   4.5 Avoid merging different file paths or different line numbers incorrectly.

5. Large JSON Summary
   5.1 Detect large JSON output.
   5.2 Extract top-level keys.
   5.3 Generate schema-like summary.
   5.4 Preserve error fields.
   5.5 Preserve small samples.
   5.6 Fallback to original output if JSON parsing fails.

6. Original Output Archive and Audit Log
   6.1 Save original output locally.
   6.2 Save compressed output locally.
   6.3 Generate original output id.
   6.4 Add original reference to compressed output.
   6.5 Write audit log entry for each compression.
   6.6 Support reading original output by id.
   6.7 Add cache cleanup strategy.

7. CLI Tool
   7.1 Create CLI skeleton.
   7.2 Implement status command.
   7.3 Implement install command.
   7.4 Implement enable command.
   7.5 Implement disable command.
   7.6 Implement uninstall command.
   7.7 Implement doctor command.
   7.8 Ensure uninstall restores previous config safely.

8. Local Daemon or Local Service
   8.1 Decide whether daemon is needed for v1 or whether CLI/local binary is enough.
   8.2 If daemon is needed, implement minimal local service.
   8.3 Add compression endpoint.
   8.4 Add status endpoint.
   8.5 Add original-output endpoint.
   8.6 Keep daemon resource usage low.

9. Safety and Fallback
   9.1 Add Safe Mode as default.
   9.2 Skip compression for short outputs.
   9.3 Skip compression when output contains unknown critical patterns.
   9.4 Fallback to original when compression confidence is low.
   9.5 Add manual disable.
   9.6 Add per-rule disable later.
   9.7 Record fallback reason in audit log.

10. Local Dashboard
   10.1 Build only after CLI and compression core are stable.
   10.2 Show current session savings.
   10.3 Show per-tool compression records.
   10.4 Show rule hit counts.
   10.5 Show fallback events.
   10.6 Allow viewing original output.
   10.7 Keep dashboard local-only.

11. Dogfood and Release
   11.1 Test on a small Node/Python project.
   11.2 Test on a medium backend project.
   11.3 Test on a larger frontend or monorepo project.
   11.4 Track compression rate.
   11.5 Track failures and fallback events.
   11.6 Write install docs.
   11.7 Write uninstall docs.
   11.8 Write privacy note.
   11.9 Prepare v1.0.0 Lite release.

Development rules:
- Work in small steps.
- Do not implement multiple major tasks at once.
- Before coding, briefly state which task node you are working on.
- After coding, update docs/progress.md.
- Run relevant tests.
- Avoid unrelated refactors.
- Do not add unnecessary dependencies.
- Do not implement out-of-scope features.
- Do not start the next major task unless asked.

Your first task:
Only do Task 0: Project Bootstrap.

Create:
- README.md
- CLAUDE.md
- docs/project-brief.md
- docs/architecture.md
- docs/roadmap.md
- docs/progress.md

Do not create product source code yet.
Do not implement hooks yet.
Do not implement compressor yet.
Do not add dependencies yet.

After finishing Task 0:
1. Print the created file tree.
2. Summarize what each document is for.
3. Tell me that the next recommended task is Task 1: Claude Code Hook PoC.
4. Stop.
```

1. Claude code prompt for v1.0.0：
```javascript
1.请你先给我规划下按照我的项目功能，要创建哪些目录，这些目录尽可能在后期开发就不动了，相当于把项目骨
  架搭建好。
2.什么你选用了python，其实我的项目最大的一个点是，要借助开源的力量，把开源的成熟方案包裹起来，选用
  python合理么？
3.我的建议也是切换到TypeScript，因为我的项目最终是客户端方式下载，并不是npm
4.根据我项目的定位，和最终目标，作为一个架构师，你觉得运行时应该选哪个方向
5.选用Bun
⏺ 完成。最终骨架：

  cc-token-guard/
  ├── package.json          ← Bun 脚本 + 依赖
  ├── tsconfig.json         ← TS 配置（bundler 模式）
  ├── .gitignore
  ├── docs/
  ├── hooks/
  │   └── fixtures/         ← Task 1 JSON fixture
  ├── src/
  │   ├── core/
  │   │   ├── compressors/  ← Tasks 3–5
  │   │   ├── safety/       ← Task 9
  │   │   └── storage/      ← Task 6
  │   ├── cli/
  │   │   └── commands/     ← Task 7
  │   ├── daemon/           ← Task 8 预留
  │   └── dashboard/        ← Task 10 预留
  └── tests/
      ├── fixtures/
      ├── hooks/
      ├── core/
      └── cli/

  现在可以进入 Task 1: Claude Code Hook PoC 了。
6.开始进入Task1
7.Task2
8.Task3
9.因为Task4，5，6都是和3一样的一种压缩策略，所以我想先跳过4，5，6，跑通全流程后再实现456.请问只有3这一个策略，足够把整体流程跑起来么？
  如果我的想法正确请跳过执行7
10. Task8
11.Task9
12.Task10
20%的7日token，成本10RMB
⏺ 推送成功。仓库地址：https://github.com/CarterShi01/cc-token-guard
  62 个文件、3712 行代码已上线，分支 main。

13.请概述目前项目实现的原理，是怎么干预claude code的。
  现在的策略是什么，以及实现的策略有没有借鉴开源。 以及对claude code有没有安全和质量风险。
  如果我现在跑起来，使用这个测试claude code，当前版本的预期效果是什么
  
  ⏺ 工作原理

  如何干预 Claude Code

  Claude Code 官方提供了一个 PostToolUse hook 机制——每次工具调用完成后，Claude Code 会把结果 JSON
  通过 stdin 传给你注册的外部命令，外部命令可以往 stdout 写一个 {"updatedToolOutput": "..."}
  来替换原始输出，也可以什么都不写（passthrough）。

  CC Token Guard 就挂在这个 hook 上：

  Claude Code 执行 Bash 命令
          ↓
  Claude Code 把结果 JSON 传给 hook 进程（stdin）
          ↓
  cc-token-guard hook 读取 → 压缩 → 写回 stdout
          ↓
  Claude Code 用压缩后的内容填充上下文窗口

  cc-token-guard install 做的事就是往 ~/.claude/settings.json 写：
  {
    "hooks": {
      "PostToolUse": [{
        "matcher": "Bash",
        "hooks": [{"type": "command", "command": "/path/to/cc-token-guard hook"}]
      }]
    }
  }

  只拦截 Bash 工具，Read/Edit/Write 等工具完全不受影响。不修改任何 Claude Code 二进制，不是
  proxy，不碰 API。

  ---
  压缩策略

  有 6 类规则，每次调用只触发一个：

  规则: install_log
  触发条件: 包含 npm warn、added N packages 等
  策略: 折叠 deprecated 警告为计数+2个示例，保留 audit summary
  ────────────────────────────────────────
  规则: test_log_pass
  触发条件: Jest/Vitest/Pytest 全部通过
  策略: 只保留摘要行（N passed, duration）
  ────────────────────────────────────────
  规则: test_log_fail
  触发条件: 有 FAIL 的测试
  策略: 完整保留所有失败块，移除通过的行
  ────────────────────────────────────────
  规则: build_log_clean
  触发条件: 无错误的编译输出
  策略: 移除 Compiling/progress 行，保留 Finished
  ────────────────────────────────────────
  规则: build_log_errors
  触发条件: 有 TS/Rust/Go 错误
  策略: 保留所有错误行+上下文，移除 progress
  ────────────────────────────────────────
  规则: json_summary
  触发条件: 输出以 { 或 [ 开头结尾
  策略: 展示 key 列表/数组计数，error 字段完整保留
  ────────────────────────────────────────
  规则: warn_dedup（预处理）
  触发条件: 任何有重复 warning 的输出
  策略: 分组去重，每类保留 2 个示例 + 计数
  ────────────────────────────────────────
  规则: generic
  触发条件: 其他所有 Bash 输出
  策略: 保留头 20 行 + 尾 20 行 + 所有关键行

  还有 6 层安全门，任意一层触发就 fallback 返回原始输出：
  1. 输出 < 500 chars → 直接 passthrough
  2. 关键行密度 > 40% → 不压缩（output 大部分是 error/stack trace）
  3. Safe Mode 下 generic 输出 < 2000 chars → 不压缩
  4. 压缩结果 ≥ 原始大小 → 自动 fallback
  5. 单条规则被 disable → fallback
  6. enabled=false → 整个 hook passthrough

  ---
  策略有没有借鉴开源

  没有直接借鉴任何开源库的算法，所有压缩逻辑是原创规则。

  思路上参考了一些通用经验：
  - Head+Tail 保留（generic 策略）— 这是日志截断的常识做法，不源于特定项目
  - 关键行检测（isCriticalLine）— 基于常见错误格式（file:line, stack trace, TS error
  codes）自定义的正则集合
  - 密度检查（safety checker）— 原创设计，类似于 "如果大部分内容都很重要就别压"

  压缩部分零外部依赖，只用了 TypeScript 标准库。

  ---
  对 Claude Code 的安全和质量风险

  质量风险（主要）：

  风险: Claude 看不到关键错误
  场景: 某个错误行的格式未被 isCriticalLine 识别，被 generic 压缩掉
  缓解措施: 密度检查 + auto-fallback + safe mode
  ────────────────────────────────────────
  风险: 压缩判断错误
  场景: 一段 npm install 输出被误判为 generic
  缓解措施: 规则是 OR 逻辑，install 检测放在最前
  ────────────────────────────────────────
  风险: JSON 摘要丢失上下文
  场景: Claude 需要 JSON 里某个嵌套字段的值
  缓解措施: 目前只能看顶层 key，是真实局限
  ────────────────────────────────────────
  风险: Safe mode 关闭时过激压缩
  场景: safeMode=false 时 generic 无 2000 char 保护
  缓解措施: 默认 safeMode=true，需手动关

  安全风险（极低）：
  - hook 进程在本机运行，无网络请求，无数据外传
  - 不能被远程利用（没有 server）
  - 最坏情况：hook 崩溃 → Claude Code 收到空输出 → Claude 可能以为命令没有输出，重新执行
  - cc-token-guard uninstall 可完全恢复原状

  ---
  当前版本跑起来的预期效果

  能看到的：

  # 安装
  cc-token-guard install && cc-token-guard status

  # 跑一个 npm install
  > npm install
  # Claude Code 收到的是压缩后的摘要，而不是几百行 deprecated warnings

  # 跑测试（Jest 全绿）
  > npm test
  # Claude Code 只看到 "X tests passed in Xs"，不看完整测试列表

  # 查看效果
  cc-token-guard dashboard
  # 显示今日节省了多少 token

  实际节省预估（基于规则类型）：

  ┌─────────────────────────────────┬──────────────┬────────────────────────┬────────────────┐
  │              场景               │ 典型原始大小 │         压缩后         │    节省比例    │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ npm install（6个 deprecated）   │ ~800 chars   │ ~250 chars             │ ~70%           │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ Jest 100 tests all pass         │ ~3000 chars  │ ~100 chars             │ ~97%           │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ tsc --noEmit 无错误（50个文件） │ ~2000 chars  │ ~100 chars             │ ~95%           │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ tsc --noEmit 有错误             │ ~800 chars   │ ~800 chars（fallback） │ 0%（保留完整） │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ 大 JSON 响应（50条记录）        │ ~5000 chars  │ ~300 chars             │ ~94%           │
  ├─────────────────────────────────┼──────────────┼────────────────────────┼────────────────┤
  │ 普通长 bash 输出（100行）       │ ~3000 chars  │ ~600 chars             │ ~80%           │
  └─────────────────────────────────┴──────────────┴────────────────────────┴────────────────┘

  当前版本的局限：
  - 如果 Claude 需要追问某个 JSON 字段的具体值，会找不到（已压缩）；可以 cc-token-guard view <id>
  手动查看原始
  - 第一次出现的一次性错误可能被 generic 压掉（密度不够高时）
  - 只覆盖 Bash 工具，Read 一个大文件不会被压缩
```
1. GPT 收集feedback：
```javascript
这是我实现完第1版本得到的结论。 两个问题：
1. 我的工具目前只是对bash命令进行压缩，这个和我们之前讨论过的所有策略相比，只是其中1条对吧？
 预期这个策略能有多少效果，对大中小分别，请你评估。 
2. 他达到了你之前开发计划里给的建议么？ 先实现P0级，我怎么感觉功能涵盖很少。 
3. 未来这单个bash的策略，能借鉴开源的思路么，开源有这个策略相应的优化项目么？
```
  你的判断基本对：**当前版本只覆盖了我们之前规划里的 P0 里最安全的一条主线：Bash / tool output 压缩。**
  它不是完整的一期产品，但它是一个很正确的第一步。
---
# 1. 当前只做 Bash 压缩，对整体策略来说占多少？
  我们之前设计的一期低风险功能大概是这些：
| 策略 | 当前是否覆盖 | 说明 |
| Bash 输出压缩 | 已覆盖 | 现在的核心能力 |
| 测试日志压缩 | 已覆盖一部分 | 通过 Bash 输出识别 Jest/Vitest/Pytest 等 |
| 构建日志压缩 | 已覆盖一部分 | 通过 Bash 输出识别 build/compile 输出 |
| 依赖安装日志清洗 | 已覆盖一部分 | npm install 类输出已经有规则 |
| warning 去重 | 已覆盖一部分 | 作为预处理存在 |
| 大 JSON 压缩 | 已覆盖一部分 | 仅当 JSON 作为 Bash 输出出现 |
| 原文归档 | 看起来已覆盖/部分覆盖 | 有 `view <id>` 就说明方向对 |
| Dashboard 统计 | 已覆盖基础版 | 能看今日节省 token |
| Read 大文件压缩 | 未覆盖 | 现在 Read/Edit/Write 不动 |
| Grep/Glob 输出压缩 | 未覆盖 | 这部分在真实 coding session 中也很有价值 |
| AST / signature mode | 未覆盖 | 第二阶段能力 |
| MCP smart_read / expand_original | 未覆盖或未完全覆盖 | 后续增强 |
| CLI install/enable/disable/uninstall/status/doctor | 看起来部分覆盖 | 你提到 install/status/dashboard，doctor/uninstall 还要确认 |
  所以一句话：
  > **你当前版本完成的是“Bash 输出压缩 MVP”，大约覆盖一期省流能力的 35%–45%，但覆盖了一期里最适合先做、风险最低、最容易验证价值的部分。**
  它不是“功能太少”，而是 **还没有进入 Read/Grep/Glob/MCP/AST 这几条更大的省流线**。
---
# 2. 只做 Bash 策略，预期能省多少？
  这里要分清楚两个层面：
  1. **单次 Bash 输出压缩率**：可以很高，70%–95% 很常见。
  1. **整个 Claude Code session 的总 token 降幅**：会低很多，因为 Claude Code 的上下文还包括用户输入、assistant 回复、Read 文件、Grep 结果、Edit diff、项目说明、历史对话等。
  你的样例里单条命令压缩率很漂亮，但不能直接等价为整场 session 省 80%。
  我给一个更保守、更接近真实使用的估算：
| 项目规模 | Bash 输出在 session 中占比 | 当前 Bash 策略对全 session 的预期节省 | 效果判断 |
| 小项目 | 5%–15% | **3%–8%** | 有感但不惊艳 |
| 中项目 | 15%–30% | **8%–18%** | 开始有明显价值 |
| 大项目 / monorepo | 25%–45% | **15%–30%** | 价值明显，尤其 build/test/install/log 多的时候 |
| 日志驱动场景 | 40%–70% | **25%–45%** | 非常明显 |
| 主要读代码/改代码场景 | Bash 占比低 | **3%–12%** | 受限明显 |
1. 01项目心得
```javascript
>>研究Prompt的Prompt：传统的瀑布模型，敏捷模型开发模式
0.项目立意讨论：背景，功能，P0P1讨论。从一开始，就做足功能拆解和项目论证。
  合并同类型，不断做减法，做最需要的P0.1
1.项目初始化：项目立意，功能，要实现的点描述清楚。 
2.项目功能推进过程：可以描述成是一个树形，子节点和父节点有
   依赖关系，但兄弟节点不依赖。然后针对局部，我们再分拆进行细化。
   对于叶子节点，可以有一开始考虑不清楚的东西，但是要把功能尽可能细化。形状类似如下树形
3.项目技术选型：核心技术点讨论 
4.项目的骨架：请你先根据项目功能实现计划，制定项目骨架，请你先给我规划下按照我的项目功能，要创建哪些目录，这些目录尽可能在后期开发就不动了，相当于把项目骨
  架搭建好。
5.项目验证与目标对齐：怎么分阶段验证功能。是web主导，来看输入输出么？ 
6.!!项目日志roadmap：记录一张表，维护项目开发进度。>>claude code会自己做，不用再做
7.最小功能集合：把项目hello world先跑通


1. 一开始如果测试或者前置环境没有安装好，一定要确保正确后再继续。否则后期很耗费token。
   就跟以前开发，先一顿集成，后来发现调试不同，最后花在调试上的时间更多一样。
```
################
# 表 1：开源省流策略优先级总表
> 排序逻辑：**先低风险、低难度、收益确定的；后高风险、高难度、收益更大但容易让 Claude 变笨的。**
你当前版本属于第 1 类：Bash / tool output compression。
| 优先级 | 策略 | 核心做法 | 风险 | 难度 | 开源出处 / 参考 | 你当前是否已做 | 建议 |
| 1 | **Bash 输出压缩** | 拦截 Bash 输出，压缩 test/build/install/log 等高噪声输出 | 低-中 | 中 | squeez 主打 hook-based Bash compression；ecotokens 也压缩 shell outputs；Claude Code issue 里也有人提议压缩 Bash/test/build/linter 输出。 | **已做** | **继续打磨到发布级** |
| 2 | **测试日志压缩** | 测试通过只保留 summary；失败保留 failing cases、assert diff、stack trace | 低 | 中 | sqz / distill 类工具普遍把 test output 作为高价值压缩对象；distill 明确面向 logs、test results、stack traces。 | 已做一部分 | 继续加强 fixtures |
| 3 | **构建 / 编译日志清洗** | 删除 progress/compiling 行，保留 error、warning、finished summary | 低 | 中 | Distill 针对 large build output/logs/diffs；Claude Code issue 也提到 test runners、build tools、linters。 | 已做一部分 | 继续做命令分类 |
| 4 | **依赖安装日志清洗** | npm/pnpm/pip/cargo/go mod 等安装输出去噪，保留冲突和错误 | 低 | 中 | gsqz 提到 CLI output pipelines，覆盖 cargo/pytest/eslint 等命令族；类似策略可扩展到 npm/pnpm。 | 已做一部分 | P0 内继续完善 |
| 5 | **重复 warning / repeated line 去重** | 相同 warning 或重复日志折叠为计数 + 示例 | 低 | 中 | squeez 提到 collapses redundant calls；gsqz 提到 collapses repeated content。 | 已做 warning dedup | 扩展到 repeated line collapse |
| 6 | **Compact command flags 引导** | 让 Claude 优先使用 `--short`、`--json`、`--silent`、`--no-progress` 等紧凑参数 | 低 | 低 | Claude Code issue 明确建议对常见 Bash 命令使用 compact output flags。 | 未做 | 很值得做，几乎零风险 |
| 7 | **大 JSON 摘要** | 大 JSON 输出变成 schema、top keys、sample、error fields | 中 | 中 | Distill / sqz / token optimizers 都把 large payload / JSON 作为压缩对象；Pith 提到 large payload offload。 | 已做基础版 | 需要更保守 |
| 8 | **原文 offload / archive** | 原文存本地，只把 pointer / summary 给 Claude | 中低 | 中 | Pith 提到 large payloads offloaded to 本地 tmp，并在 context 留 pointer。 | 已做/部分做 | 必须做扎实 |
| 9 | **Dashboard / savings 可视化** | 展示 savings、规则命中、fallback、原文查看 | 低 | 中 | ecotokens 有 TUI dashboard；claude-context-optimizer 强调 heatmaps、ROI reports、budget alerts。 | 已有基础版 | P0 产品信任核心 |
| 10 | **Grep 结果 cap / grouping** | Grep 结果过多时限制数量、按文件分组、保留 top matches | 中低 | 中 | Pith 明确提到 Grep results capped at 25 matches。 | 未做 | Bash 稳定后做 |
| 11 | **Read 大文件 skeleton / signature** | 大文件只给 imports、types、functions、signatures、结构摘要 | 中高 | 高 | Pith 声称 file reads skeleton only；squeez 也有 signature-mode for code reads。 | 未做 | 第二阶段，谨慎 |
| 12 | **Read generated / lock / minified 文件摘要** | 对 package-lock、dist、minified、generated 文件只给摘要 | 中 | 中 | 属于 file-read compression 的低风险子集，可参考 Pith / squeez 的 read/signature 思路。 | 未做 | 可以早于源码 skeleton |
| 13 | **MCP auto_optimize / smart tools** | 通过 MCP 提供 `auto_optimize`、`smart_read`、`expand_original` 等工具 | 中 | 高 | Distill 是 MCP server，提供少量 always-loaded tools；token-optimizer-mcp 也走 MCP + caching/compression。 | 未做 | 第二阶段 |
| 14 | **Cross-call dedup / session cache** | 同一输出、同一文件、同一命令重复出现时只保留 diff 或引用 | 中 | 高 | squeez 提到 collapses redundant calls；token-optimizer-mcp 强调 caching。 | 未做 | 很有价值，但需要 cache 设计 |
| 15 | **Code execution batching** | 把多次 shell/code execution 合并成一次结果摘要 | 中 | 高 | Distill 提到用少量工具替代多次 individual calls。 | 未做 | 后期 |
| 16 | **CLAUDE.md / docs 压缩** | 项目文档分层，减少 Claude 每次加载的长期上下文 | 低 | 中 | claude-token-optimizer 主打压缩 Claude Code 文档上下文。 | 未做 | 可作为辅助功能 |
| 17 | **输出风格压缩 / terse persona** | 让 Claude 少废话，减少 assistant 输出 token | 中低 | 低 | squeez 提到 injects a terse prompt persona；Caveman 类思路也属于输出风格压缩。 | 未做 | 可以选做，但影响体验 |
| 18 | **本地依赖图 / 语义索引** | 通过 dependency graph / semantic index 减少盲目读文件 | 中高 | 高 | 社区有人分享 local dependency graph 减少 Claude Code token usage。 | 未做 | 后期，不做 v1 |
| 19 | **AST / repo map / semantic search** | 基于 AST、symbol、repo map，让 Claude 先看结构再读源码 | 中高 | 高 | Pith/squeez 的 file skeleton/signature 属于这一方向，Distill 也提到 AST smart file read。 | 未做 | 第二/三阶段 |
| 20 | **Rolling context / 历史摘要** | 长会话中旧上下文自动总结或替换 | 高 | 高 | 社区已有 rolling context / context optimizer 思路，但这是高风险信息损失区。 | 未做 | 不建议 v1 |
| 21 | **API proxy / router 压缩** | 代理 API 请求，在发送模型前统一压缩 | 高 | 高 | claude-code-router 类项目说明 request/response transformation，但这条信任和合规风险最高。 | 未做 | 不建议 v1 |
## 结论
你现在做的是：
> **优先级 1–5 的一部分：Bash 输出压缩 + test/build/install 压缩 + warning 去重 + JSON summary + dashboard 基础。**
这不是少，而是正确的起点。
下一步不应该立刻跳到 AST / MCP / 向量索引，而应该先把 **Bash-only 压缩做成发布级稳定能力**。
---
# 表 2：当前 Bash-only 版本打磨到可发布级别的优先级
| 优先级 | 要做的事 | 为什么重要 | 验收标准 |
| P0 | **Hook 崩溃 passthrough** | 这是最关键安全线。hook 崩溃时不能让 Claude 看到空输出或错误输出 | 任意异常时返回 passthrough 或不写 `updatedToolOutput`；Claude Code 原始输出不丢 |
| P0 | **install 前备份 ****`~/.claude/settings.json`** | 安装类工具必须可恢复 | 安装前生成 timestamp backup；重复安装不覆盖历史备份 |
| P0 | **uninstall / restore 强可靠** | 用户敢试的前提 | `uninstall` 后完全移除 hook；`restore` 可恢复安装前 settings |
| P0 | **status / doctor 命令** | 方便用户和你自己 debug | 能检查 hook 是否安装、路径是否存在、enabled 状态、archive 路径、dashboard 状态 |
| P0 | **golden fixtures 测试体系** | 没有 fixtures，压缩规则会越改越飘 | 每条规则至少 3 个 fixture：normal、edge、fallback |
| P0 | **真实 Bash 输出样本库** | 当前规则是否靠谱，必须靠真实样本验证 | 收集 npm/pnpm/yarn、pytest、jest、vitest、tsc、go test、cargo、pip、docker 等输出样本 |
| P0 | **command family detector** | 现在规则如果只靠内容判断，容易误判 | 识别 test/build/install/git/json/generic 等命令族，并记录 command family |
| P0 | **unknown command 保守策略** | generic 是最大质量风险 | unknown/generic 只对很长输出压缩；默认保留更多 head/tail 和关键行 |
| P0 | **critical line 规则增强** | 防止错误行被压掉 | 覆盖 file:line、stack trace、TS/Rust/Go/Python/Node 错误、exit code、assert diff |
| P0 | **压缩结果必须带 original id** | Claude 或用户需要找回原文 | 每次压缩输出里都包含 `Original output archived: <id>` 或等价标记 |
| P0 | **原文 archive retention / cleanup** | 本地原文会快速膨胀 | 支持按天数/大小清理；默认保留最近 N 天 |
| P0 | **dashboard 显示 fallback** | 不仅要显示省了多少，也要显示什么时候没压 | dashboard 有 compressed、passthrough、fallback、disabled 统计 |
| P0 | **Safe Mode 默认开启且不可默默关闭** | 发布版必须保守 | 默认 safeMode=true；关闭时 CLI/dashboard 明确提示风险 |
| P0 | **性能上限测试** | hook 不能拖慢 Claude Code | 100KB、1MB、5MB 输出压缩耗时可接受；超大输出有超时保护 |
| P0 | **hook 超时保护** | 避免 Claude Code 卡死 | 压缩超时自动 passthrough |
| P0 | **本地 archive 隐私说明** | 原文可能包含 secret/token/log | README 明确说明存储路径、清理命令、不上传云端 |
| P0 | **dogfood 三类项目** | 发布前必须知道真实效果 | 小项目、中型后端、大型前端/monorepo 各跑至少一轮真实任务 |
| P1 | **repeated line collapse** | 比 warning dedup 更通用 | 重复 progress/retry/download/watch/log 行可折叠 |
| P1 | **compact command suggestion** | 低风险省流 | 对 `npm test`、`pytest`、`tsc`、`cargo` 等建议/引导更紧凑参数 |
| P1 | **JSON summary 保守增强** | 当前 JSON 只看 top keys 容易丢关键值 | 小 JSON 不压缩；保留 error subtree；保留前 2–3 个 sample |
| P1 | **secret pattern detection** | archive 里可能存敏感内容 | 检测 API key/token/password 样式，dashboard 给风险提示；不要默认上传 |
| P1 | **per-rule disable 持久化** | 用户遇到问题能绕开单规则 | `disable-rule json_summary` 后配置持久保存 |
| P1 | **audit log schema 固定** | 后续 dashboard/MCP/license 都依赖 | 统一 session_id、tool、rule、sizes、fallback_reason、original_id |
| P1 | **压缩率口径修正** | 防止宣传过度 | 统一用 estimated tokens；不要写“真实账单节省” |
| P1 | **dashboard original viewer** | 解决信任问题 | 能按 original id 查看原文；仅 localhost |
| P1 | **Windows/macOS 路径兼容** | 你未来要双平台发布 | archive/settings/hook path 都通过跨平台路径处理 |
| P1 | **安装幂等性** | 用户重复 install 不应该搞坏配置 | 多次 install 结果一致，不重复写 hook |
| P1 | **日志级别控制** | 避免工具自己产生噪声 | silent/normal/debug 三档 |
| P2 | **Grep / Glob 输出压缩探索** | Bash-only 之后最自然扩展 | 先设计，不急着发布 |
| P2 | **Read 大 JSON / log 压缩探索** | 比源码 Read 风险低 | 只处理 JSON/log/generated，不处理普通源码 |
| P2 | **MCP ****`view_original`** | 让 Claude 可主动取原文 | Claude 能通过工具请求某个 original id |
| P2 | **TUI / Web dashboard 改进** | 增强产品体验 | 可视化更好，但不是 P0 |
| P2 | **代码签名 / 打包准备** | 真正公开分发需要 | v1.0 前必须规划，但 Bash-only 内测阶段可后置 |

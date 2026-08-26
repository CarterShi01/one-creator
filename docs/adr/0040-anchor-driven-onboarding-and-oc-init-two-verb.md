---
id: "0040"
title: "锚驱动的项目接入与隔离 + oc-init 两动词模型(接入 / --fresh)"
status: accepted
date: 2026-06-22
deciders: [founder, architect]
tags: [onboarding, oc-init, anchor-driven, isolation, slug, two-verb, glue-only]
decision: "把'某目录用不用 OC'的判据从'board 可达 + slug 启发式(basename/git-remote)'收敛成唯一 opt-in 真相 = `.oc/project` 锚是否存在(或 OC_PROJECT env 显式);手侧三处(oc-gate 激活门 / squad_gate 路由门 / squad-sync 写路径)共用单一判据 `oc_project.oc_slug`(env > `.oc/project` 锚 > 非 OC 项目,**不回落 git-remote/basename**)→ 没锚 = 硬静默零干扰、修撞名漏。彻底删旧扁平 `.oc-project` 锚(脑侧 project.py 也统一只读 `.oc/project`),不留兼容歧义。把 oc-init 拆成两动词:`oc-init [slug]`(项目目录里跑)= 接入(建 `.oc/project` 锚[slug=arg 或 basename + 回显确认] + 幂等 ensure 脑侧 registry/board + webui workspace + 惰性幂等确保 env);`oc-init --fresh`(任意目录)= 只刷 env(声明投影)。commands 不纳门(全局可见但惰性,不主动敲无干扰)。"
why: "排查'没锚能不能保证对其它项目零污染'时读码发现:当时的隔离不是锚驱动,而是 board 可达 + slug 启发式 + fail-silent 凑出的软隔离 —— 三个真漏:① 撞名(非接入目录凭 basename/git-remote 撞上已接入 slug → 漏别人 squad / 误激活 hooks);② oc-gate 只读旧 `.oc-project`、看不见新 `.oc/project`(漂移 bug);③ 命令面全局裸露。创始人要的心智模型本就是'没锚=不使用=隔离',而代码没做到。把判据收敛到锚(声明即真相,符合 as-code 纪律)使'没锚=硬静默零污染'成为确定性保证。此前 oc-init 是'每机从 repo 跑一次'的机器级脚本,与'在项目目录接入'的设计矛盾;按动词切(接入 / --fresh)消解机器级那个'产出为零的独立步骤'——机器前置(声明投影,幂等)变成接入的惰性确保 + 显式 --fresh 刷新。旧 `.oc-project` 已无人写、现存项目零遗留,保留兼容读只是歧义,创始人定直接删(别的机器遗留靠重新接入补锚)。"
design_refs: ["hand-installation", "authorities"]
superseded_by: null
depends_on: ["0038", "0039", "0004"]
related_to: ["0007", "0011", "0013"]
---

# 0040. 锚驱动的项目接入与隔离 + oc-init 两动词模型

> **一句话(Y-statement)**:在"ADR 0039 把项目 slug 锚统一成 `.oc/project`、但手侧三处门的隔离判据仍是 'board 可达 + basename/git-remote 启发式' 的软隔离"的 context 下,面对"撞名漏 squad / 误激活 hooks、oc-gate 不读新锚的漂移、命令面裸露 —— '没锚=不使用' 的心智模型代码没兑现"的题,我们决定**把 opt-in 判据收敛到唯一真相 `.oc/project` 锚(或 OC_PROJECT env),手侧三门共用单一判据 `oc_project.oc_slug`(不回落 git-remote/basename),彻底删旧 `.oc-project`,并把 oc-init 拆成 '接入(项目目录)/ --fresh(刷 env)' 两动词**,放弃"软隔离 + 兼容旧锚 + 机器级独立接入步骤",以达成**确定性隔离(没锚=硬静默零干扰)· 单一判据无歧义 · 接入即惰性确保 env**,接受**别机遗留 `.oc-project` 需重新接入补锚的一次性成本**,且 **glue-only**(commands 不纳门,惰性即可)。

## 为什么 / 取舍

读码实证三个软隔离漏(详见 [`docs/design/3-surfaces/surfaces.md`](../design/onboarding.md) §6),根因 = 判据键是 resolved slug(含 basename/git-remote 回落)+ board 可达,**不是锚**。收敛到锚:

| | 软隔离(改前) | 锚驱动(本 ADR) |
|---|---|---|
| opt-in 判据 | board 可达 + slug 启发式 | `.oc/project` 锚(或 `OC_PROJECT` env) |
| 没锚目录 | 可能凭撞名误激活 / 每 session 查脑往返 | 硬静默(hooks 退出 / OC 角色 deny),零脑往返 |
| 判据数 | 三门各自启发式 | 一个 `oc_project.oc_slug` |
| 旧 `.oc-project` | 兼容读(歧义) | 删除(统一 `.oc/project`) |

**oc-init 按动词切(非按层)**:机器级声明投影本就幂等、单独跑产出为零 → 溶解成接入的惰性确保 + `--fresh` 刷新;接入主动词在项目目录跑,兑现"项目粒度、执行一次、永久生效"。

**commands 不纳门**:CC slash 命令无原生 per-project 开关;但命令惰性(不主动敲无干扰),纳门 ROI 低 → 接受现状(创始人定)。

## 后果
- **好**:没锚 = 行为等于原生 CC、零干扰的确定性隔离;撞名漏 + `.oc/project` 漂移修复;一个判据易维护;`oc-init` 一条命令接入一个项目。
- **代价**:别的机器上遗留的旧 `.oc-project` 失效(需重新 `oc-init` 补 `.oc/project`);跨机/远程手的"接入建 registry"目前假设同机 / 共享 hermes-home,远程经 brain-mcp 的接入留待。
- **后续**:commands 不纳门已定;若将来确需 per-project 命令面再议。
- **改的设计章节(design_refs)**:`onboarding`(已同步:§2 两动词、§3 锚=唯一 opt-in、§6 已修、§7 不变式、§8 证据)。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 [`docs/design/3-surfaces/surfaces.md`](../design/onboarding.md)。

# S0 · 全新接入 / 抹盘重来(安装面)

**目标**:一台"没见过 OC"的机器,从零到能干活,全程用户黑盒入口。兼测缺失动词 `oc leave`(wipe.sh 原型)。

**旅程**(默认目标机 = L2 `l3-host`,`OC_S0_HOST` 可换;`OC_S0_HOST=local` 测本机):
1. `wipe --yes` 抹掉手侧 OC 痕迹(命令/hooks/agents/MCP 注册/squad 缓存/oc 客户端/项目锚)
2. `curl -fsSL http://<脑>:8932/oc | sh` —— **一行自装**(v5 修复的验收点)
3. 项目目录 `oc join`(烙印回退生效则零 env;否则按提示带 OC_BRAIN = 记入摩擦)
4. `oc doctor` 全绿(含注册端点探活)
5. (选跑,花钱)开 CC 问"/brain 怎么用" —— 新机自助上手

**断言**:自装落 `~/.local/bin/oc`;锚 `.oc/project`;四命令+hooks+agents 物化;doctor 探活可达;
wipe 后无 OC 冒头(反向验证 wipe 干净)。

**预算**:步骤 1–4 免费(纯 shell);步骤 5 一次 haiku(~$0.1)。

**跑法**:`./journey.sh`(全免费步)/ `./journey.sh --only S0_BRAIN`(补步骤 5)。

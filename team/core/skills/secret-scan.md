---
name: secret-scan
description: 当 security 角色审一个 PR/diff/仓库要找泄漏的密钥/令牌/凭证时,用本 skill 跑确定性 secret 扫描——壳调 gitleaks(快·广,扫 git 历史+工作树)+ trufflehog(验证型·深,验活凭证、扫非 git 面)。任一命中高熵/已知格式凭证 = Critical → block merge 并出定位(file:line + 凭证类型 + 是否已验证)。security 拥有。这是 security 角色 charter "PR secret 审" 的硬缺口补丁:别只靠 LLM 肉眼看 diff,密钥要用扫描器确定性抓。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [security, secret-scanning, gitleaks, trufflehog, block-merge]
---

# secret-scan

security 角色审 secret 泄漏的**确定性**手段。LLM 肉眼看 diff 会漏高熵串/编码凭证;扫描器不会。

> 工具是底座二进制(`gitleaks` / `trufflehog`),按名直接调;未装即降级提示(`have <bin>` 不通 → 报"需装 X,暂以 LLM 模式降级"并继续,不静默跳过)。

## 何时用(触发线索)
- security 角色领到一张 PR 审查卡 / "扫这个仓有没有泄漏密钥";
- 看见 diff 里出现疑似 token/key/连接串/`.env`/证书;
- 合入前的安全门(Critical → block merge)。

## 步骤
1. **快扫(gitleaks,广度)**:`gitleaks detect --source . --redact --report-format json --report-path /tmp/gitleaks.json`(审 PR 用 `gitleaks protect --staged` 或对 diff 范围 `--log-opts`)。`--redact` 防把真凭证写进日志/看板。
2. **深扫 + 验证(trufflehog,深度)**:`trufflehog filesystem . --only-verified --json`(或 `trufflehog git file://. --since-commit <base>`)。`--only-verified` = 只报实际能用的活凭证,压噪。trufflehog 还能扫 git 之外(S3/docker 镜像/CI 配置)。
3. **汇总分级**:把两器命中合并去重,每条给 `file:line · 凭证类型 · 是否已验证(trufflehog verified=活的最高危)· redacted 片段`。
4. **裁决**:任一**已验证**凭证或明确格式(AWS AKIA/私钥块/数据库 URL 带密码)= **Critical → block merge**(security charter 红线);疑似高熵未验证 = warning 需人确认。
5. **报告纪律**:**绝不把未脱敏的真凭证**写进看板/PR 评论/日志——只写类型+位置+redacted。命中真凭证时提示"该凭证已进 git 历史 = 单向门,须轮换作废,不是删一行了事"。

## 纪律
- **确定性优先**:secret 判定靠扫描器,不靠 LLM 印象;两器互补(gitleaks 广扫历史 / trufflehog 验活+非 git 面),都跑。
- **不改实现**:security 只审与 block,不替作者删密钥/改代码(交回作者)。
- **redact 铁律**:任何输出面(看板/评论/runlog)都脱敏;命中=提醒轮换,因为进了 git 历史的密钥删行无效。
- **降级透明**:工具没装就明说降级到 LLM 模式,别假装扫过。

---
name: owasp-asvs-review
description: 当 security 角色要对一个 PR/功能做"OWASP 审"时,用本 skill 拿 OWASP Top-10 + ASVS 当结构化 rubric 逐条过(注入/认证/访问控制/加密/SSRF/反序列化/配置/日志…),每条给 通过/风险/不适用 + 证据 file:line,Critical 项 block merge。security 拥有。这是 charter "OWASP 审" 的方法论补丁:把模糊的"看看安不安全"变成可复核、可回归的 checklist,补 SAST(semgrep)抓不到的逻辑级漏洞(越权/IDOR/业务逻辑)。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [security, owasp, asvs, threat-review, block-merge]
---

# owasp-asvs-review

把"OWASP 审"从模糊印象变成**结构化 rubric**。补 SAST(`semgrep`)的盲区:工具抓模式级漏洞(注入/XSS/硬编码),**逻辑级漏洞(越权/IDOR/业务流绕过)要靠这套 checklist 人审**。

> 标准源:OWASP Top-10(2021)+ ASVS v4/v5(应用安全验证标准)。methodology,不是工具。

## 何时用
- security 领到 PR/功能安全审卡(尤其碰认证/授权/数据访问/外部调用/文件处理);
- 设计期想先过一遍威胁面(配 architect 的 mcp-builder/threat-modeling)。

## 步骤 — 逐条过(命中即给 file:line 证据)
1. **A01 访问控制**:每个改动的端点/操作——谁能调?有没有对象级授权(防 IDOR:用户 A 能不能拿 B 的 id 读 B 的数据)?默认拒绝?
2. **A02 加密失误**:敏感数据传输/存储是否加密?有没有弱算法/明文密码/可预测随机?(密钥本身走 [[secret-scan]])
3. **A03 注入**:SQL/NoSQL/命令/LDAP/模板注入——参数化了吗?用户输入到达解释器前是否校验/转义?(semgrep 先扫,这里补 semgrep 漏的拼接路径)
4. **A04 不安全设计**:这个功能的威胁模型是什么?有没有滥用场景(限流/重放/越权流转)未防?
5. **A05 配置错误**:默认凭证/调试开关/过宽 CORS/泄漏栈帧/目录列举?
6. **A06 脆弱依赖**:走 `trivy`/`osv-scanner`(SCA);本条只确认"有没有引入新的已知 CVE 依赖"。
7. **A07 认证失效**:口令策略/会话失效/MFA/暴力破解防护/凭证填充?
8. **A08 数据完整性**:不可信反序列化?CI/CD 与依赖供应链完整性(配 [[mcp-scan]] 扫 MCP/skill 供应链)?
9. **A09 日志监控失效**:安全事件有没有记?会不会把敏感数据/凭证记进日志(反模式)?
10. **A10 SSRF**:有没有用用户输入发起服务端请求且没限制目标(内网/元数据端点)?
11. **裁决表**:每条输出 `通过 / 风险(高·中·低) / 不适用` + 证据 `file:line` + 修复建议。**任一高危(可利用的越权/注入/SSRF/认证绕过)= Critical → block merge**。

## 纪律
- **可复核可回归**:结论挂在具体条目 + 代码锚点,不是"感觉不安全";同一 PR 再审结果应一致。
- **分工不越界**:依赖 CVE → `trivy`/`osv-scanner`;secret → `secret-scan`;模式级 → `semgrep`;**本 skill 专补逻辑级/设计级**人审。
- **只审不改**:出结论与 block,不替作者改实现。
- **Critical 红线**:可利用的访问控制/注入/认证类 = 确定性硬门,block 不商量(security charter)。

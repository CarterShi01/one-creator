# Cockpit 企业 UI 同场景 PoC

该实验隔离比较两个候选，不修改 `cockpit/web`，也不向生产包安装依赖：

- `patternfly.html`：PatternFly React 6.6.1 + Cockpit Floorplan Contract；
- `ui5.html`：UI5 Web Components React 2.26.0 + Fiori Object Page / Flexible Column Layout。

两个入口只共享：

- `src/shared/fixture.ts`：同一份 `algorithm_practice` 业务数据；
- `src/shared/route.ts`：同一组 query-param、History 与 deep-link 规则；
- `src/shared/base.css`：Cockpit 语义 token 和平台无关视觉合同。

它们不共享 React UI 组件。当前完成的是场景 A 的 Web 子集：
`Space → Project → 四个材料 Tab → Task #305 → detail`，覆盖 F0 / F2 / F6。

## 运行

```bash
npm install
npm run build
npm run preview -- --port 4175
```

然后访问：

- `http://127.0.0.1:4175/patternfly.html`
- `http://127.0.0.1:4175/ui5.html`

深链示例：

```text
/patternfly.html?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305
/ui5.html?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305
```

实测记录见 [`evidence/scenario-a-web-validation.md`](evidence/scenario-a-web-validation.md)。

## 非目标

- 不是生产迁移分支；
- 不改变既有 IA、Contract、Authority 或 Omnigent ownership；
- 不把桌面树/表/图原样压缩进 iOS；
- 当前不声称 iOS、Windows、容器、性能或完整可访问性已经通过。

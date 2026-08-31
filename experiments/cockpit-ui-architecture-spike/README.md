# Cockpit UI Architecture Spike

该目录是 RFC 的隔离技术验证，不属于 Cockpit production build、deploy 或 runtime：

- 不 import `cockpit/web`；
- 不请求 Cockpit API；
- 不写业务数据；
- Omnigent iframe 使用静态 Provider mock，只验证宿主布局和状态边界；
- 所有 fixture 都是用于评审的静态 Cockpit 语义数据。

## Review

```bash
cd experiments/cockpit-ui-architecture-spike
npm install
npm run storybook
```

浏览器打开 `http://127.0.0.1:6006`，依次 Review：

1. `Standard Operations`：页面身份、全宽二级 Tab、Toolbar、数据密度和 Dialog；
2. `Tree Browser`：搜索、展开/选择、行内操作和详情关系；
3. `Embedded Workbench`：全高嵌入、Provider 边界和独立打开 fallback。

独立应用入口：

```bash
npm run dev -- --port 6173 --strictPort
```

## Verification

```bash
npm run build
npm run build:storybook
```

限制与验证结果见同目录 `VALIDATION.md`。

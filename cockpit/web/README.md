# React + TypeScript + Vite

## OC Cockpit Web

浏览器只访问同源 `/api`，不直接连接 OC App 或私有 Cockpit Backend。

### 人工调试:始终使用线上真实数据

```powershell
npm run dev
```

它会调用仓库根的 `dev-live.ps1`:弹窗读取 admission token → 经公网 Gateway 预检 →
启动本地 Panel → 启动 Web。页面状态栏固定显示“线上”,读取与写入都是真实线上操作。
本地服务只监听 `127.0.0.1`;退出命令会清理 Panel 子进程和 token 环境变量。

### Fixture 只用于自动化回归

Playwright 配置显式调用 `dev:vite` 并注入 `VITE_OC_OFFLINE=1`。只有需要定位 fixture
本身时才手工执行:

```powershell
$env:VITE_OC_OFFLINE='1'
npm run dev:vite -- --host 127.0.0.1 --port 5203
```

不要用这一模式做日常人工调试;fixture 不能回答线上数据是否真实完整。

### 验证

```powershell
npx tsc -b --force
npx oxlint src
npm run build
npx playwright test
```

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `oxlint-tsgolint` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.

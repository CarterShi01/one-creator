# Cockpit 人类控制面重构浏览器证据

生成时间：2026-08-27（Asia/Shanghai）
运行方式：`VITE_OC_OFFLINE=1 npm run dev:vite -- --host 127.0.0.1 --port 5196 --strictPort`

| 文件 | 视口 / 旅程 |
| --- | --- |
| `today-1440.png` | 桌面 Today 注意力入口 |
| `workitem-1440.png` | 桌面 WorkItem 业务控制详情 |
| `system-health-1440.png` | 桌面逐源健康与存储收据 |
| `system-health-1024.png` | 1024px 两列健康卡片降级 |
| `today-390.png` | 390px Today 与固定底栏 |
| `more-390.png` | 390px 次级入口“更多”菜单 |
| `workitem-390.png` | 390px WorkItem 详情 |
| `desktop-trace.zip` | Today → WorkItem → 系统与设置桌面浏览器 trace |

这些截图是人工视觉验收证据，不替代生产事实链路测试。离线 Fixture 只用于布局与交互回归；数据真实性由 Panel Snapshot contract、成员/伙伴服务旅程与 OC App Python 门禁承担。

生产部署、真实登录、MCP、WorkItem 写闭环、旧容器退场和恢复证据见
[`DEPLOYMENT.md`](./DEPLOYMENT.md)。

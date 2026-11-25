# 管理对象与设置入口 · 效果图

只供查看，看完可以删除这个分支。

## 实施结果（2026-11-25，分支 `feat/management-scope`）

下面是实现后的真实页面，在开发机上用界面合同的假数据截取（字体是开发机的替代字体）。之后各节是评审时的示意图。

| | |
| --- | --- |
| 主机 › 概览（远程主机；左下「有更新」） ![](img/result/01-host-overview.png) | 主机 › 概览（这台电脑上的 OC） ![](img/result/05-local-overview.png) |
| 右上只有人 ![](img/result/02-account-menu.png) | 退出登录先确认 ![](img/result/03-sign-out-confirm.png) |
| 左上主机下拉 ![](img/result/04-host-menu.png) | 应用设置 › 关于与更新 ![](img/result/06-app-settings-updates.png) |
| 应用设置 › 外观 ![](img/result/07-app-settings-appearance.png) | 连接：主机连不上 ![](img/result/08-connection-unreachable.png) |
| 连接：停止这台电脑上的 OC ![](img/result/09-connection-local-stop.png) | 主机 › 文件 ![](img/result/10-files.png) |
| 主机 › 文件：选中后预览 ![](img/result/10b-files-preview.png) | 页面骨架：工作（页签在操作上方） ![](img/result/11-work-skeleton.png) |
| 页面骨架：Agent（没有页签） ![](img/result/12-agent-skeleton.png) | 页面骨架：自动化 › 消息 ![](img/result/13-messages-skeleton.png) |
| 页面骨架：主机 › 运行状态 ![](img/result/14-status-skeleton.png) | |

---


只供查看，看完可以删除这个分支。对应设计：
`docs/briefs/oc-management-scope-information-architecture-design.md`（改动在本地，尚未提交）。

这些是按当前客户端的暖白色调画的示意图，不是真实应用截图；图标和列表内容是占位。

第三版新增 A、B 两节。第 1 节以后是第二版的图，其中侧栏和页面标题还是旧样子（主机下有“设置”、
页内有标题行），以 A、B 两节为准。

## A. 主机下面不再有“设置”

![主机概览](img/skeleton/host-overview.png)

主机的子项直接是：概览、文件、成员、运行状态。概览只有位置、版本、自动更新三行；访问地址并在“位置”
一行里；文件有自己的子项，概览里不再放。

文件页按 Windows 资源管理器、macOS Finder 的样子做：左边目录树，中间路径栏和列表，右边预览。
单击选中并预览，双击打开，右键出菜单。图里只有主机现在支持的动作，没有新建、重命名、删除。

![文件](img/skeleton/host-files.png)

## B. 统一页面骨架

现在是两套模板，顺序相反，而且页名重复三四次：

| 现在的 Agent 页：操作条 → 标题 → 页签 | 现在的系统页：标题 → 页签，没有操作条 |
| --- | --- |
| ![现在的 Agent 页](img/now/agent.png) | ![现在的系统页](img/now/appearance.png) |

统一成四行，顺序固定，中间两行没有就不出现：

| 行 | 放什么 | 对应的层级 |
| --- | --- | --- |
| ① 顶栏 | 模块 / 页面 + 一句摘要 | 一级、二级（与侧栏一致），页名只在这里出现一次 |
| ② 页签 | 同一页的不同视图 | 三级 |
| ③ 操作 | 对当前视图做什么；右侧是筛选 | — |
| ④ 内容 | | |

三级导航在操作上面，因为页签决定看哪个视图，操作是对这个视图做事。

有页签、有操作（工作）：

![工作](img/skeleton/sk-work.png)

没有页签、有操作（项目；自动化 / 消息）：

![项目](img/skeleton/sk-projects.png)

![消息](img/skeleton/sk-messages.png)

有页签、没有操作（主机 / 运行状态；应用设置）：

![运行状态](img/skeleton/sk-status.png)

![应用设置](img/skeleton/sk-app.png)

都没有（主机 / 概览）：

![概览](img/skeleton/sk-overview.png)

## 1. 三个角各管一个对象

![三个角](img/01-three-corners.png)

| 位置 | 管什么 | 内容 |
| --- | --- | --- |
| 左上 | 连的是哪台主机 | 主机位置、连接状态；下拉里换主机、断开 |
| 左下 | 这个应用 | 应用设置（更新好了在这里出角标）、帮助与文档 |
| 右上 | 人 | OC 账户、退出登录 |
| 侧栏第六项 | 主机 | 文件、设置、运行状态 |

## 2. 左上：下拉

![主机下拉](img/02-host-dropdown.png)

灰色那一行是未来：一个账户能进多台主机时，这里就是主机切换器。

## 3. 连接页（主内容区）

![连接页](img/03-connection-page.png)

三段：这台电脑上的应用、连接、主机。两个版本号只在这里并排出现，这里没有任何更新按钮。

主机连不上时，哪一段出问题哪一段变红：

![连不上](img/08-offline.png)

## 4. 左下：应用设置（主内容区）

![应用设置](img/04-app-settings.png)

## 5. 右上：只有账户

![账户菜单](img/05-account-menu.png)

## 6. 账户和主机里的权限有什么区别

![三层](img/10-layers.png)

主机的成员页。灰色部分是未来，今天只有所有者一人：

![成员](img/06-members.png)

## 7. 本地模式

![本地模式](img/07-local.png)

## 8. 唯一保留的弹窗：确认框

![退出登录](img/09-signout.png)

规则：看和设用页面，选用下拉，只有确认不可撤销的动作才用小确认框。

## 附：名字怎么选

![三个名字对比](img/00-names.png)

| 候选 | 好处 | 问题 |
| --- | --- | --- |
| **主机**（采用） | 大众都懂：东西在哪台机器上跑。和「OC 应用」一眼分得开 | 略偏硬件感 |
| OC 中心 | 内部文档一直这么叫 | 和侧栏里的「中控」只差一个字 |
| 系统（现状） | 不用改 | 像操作系统，也像软件本身 |
| 我的 OC | 亲切，官网已在用 | 应用也是「我的 OC」，分不开两个更新 |
| OC 服务 | 技术上最准 | 容易和官方的会员「服务」混 |

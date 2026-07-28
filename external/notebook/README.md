# external/notebook — notebook「壳」槽位

notebook 知识中枢的**人用壳(编辑器/服务端)**的接入槽。属 `external/` 桶:**第三方·预构建服务(只配置、不 build)**。

> 为什么是 `notebook/<壳>` 两级,而 `router/` 是扁平的?
> 因为**壳是可替换件,地基不是**。notebook 的承重墙永远是「纯 md 文件 + git」(住在 `hermes-home/notebook`);
> 上面的壳(SilverBullet / 未来可能的 Wiki.js / Obsidian-server / 自研…)可换、可并存。
> 这一级 `notebook/` 就是那个槽,二级放当前实现,显式表达「以后能换壳」。
>
> 架构与分层(文本/二进制/理解三层、Phase 1/2)见 [`../../docs/notebook-architecture.md`](../../docs/notebook-architecture.md)。

---

## 当前实现:SilverBullet(`silverbullet/`)

**预构建·钉 digest 直拉,无 vendor 源码、无 build**(同 router 的接法,不同于 webui/agent 的源码 build)。

| 维度 | 现状 |
|---|---|
| 镜像 | `ghcr.io/silverbulletmd/silverbullet@sha256:…`(版本/digest 见[根 README 版本表](../../README.md)) |
| compose 服务 | `silverbullet`(见 `../../docker-compose.yml`) |
| 空间(space) | 挂 `./hermes-home/notebook:/space` —— **纯 md 即真身,真 single-source**(人编辑 / 手经 `/notebook` 读写 / 大脑直读,同一份) |
| 宿主侧配置文件 | **无**。SB 的配置在 space 内(`CONFIG.md` / Space Lua)→ 所以 `silverbullet/` 子目录现为**空占位** |
| 访问 | localhost `:3000`;公网走**子域名**(SB 不支持子路径)+ 安全层,见 [`../../docs/remote-access.md`](../../docs/remote-access.md) |
| 鉴权 | `SB_USER=user:password`(空=localhost 免鉴权);放根 `./.env`(gitignore)或 export |
| 运行时产物 | SB 索引/插件(`.silverbullet*` / `_plug/`)由 `hermes-home/.gitignore` 排除,不进备份 |

### 怎么配置
- **改口令**:根 `./.env` 里设 `SB_USER=你的用户:强口令`,`docker compose up -d silverbullet` 生效。
- **改 SB 行为/外观**:编辑 space 内的 `CONFIG.md`(SB v2 的 Space Lua 配置),即 `hermes-home/notebook/CONFIG.md`。
- **升级版本**:改 `docker-compose.yml` 里 silverbullet 的 `@sha256` digest(流程见 [`../../docs/upgrading.md`](../../docs/upgrading.md))。

### `silverbullet/` 子目录干嘛的
当前**空占位**(SB 无宿主侧配置)。预留给将来**确需落宿主**的 SB 配置/状态(届时在此放文件并在 compose 加挂载)。

---

## 未来想改 SilverBullet 源码 → 从「预构建」迁到「源码 build」

当你需要改 SB 源码(改默认、内置插件、打补丁),就从 `external/` 桶迁到 **`vendor/` 桶**,和 webui/agent 同路:
1. `git clone` SB 源码到 `vendor/silverbullet`,钉 commit。
2. 在 `docker/silverbullet/Dockerfile` 写 CC overlay(`FROM` 上游 base + 你的改动)。
3. `infra/infra-ops/up.sh` 里加一行 build;compose 把 `image: …@sha256` 换成 `build:` + `image: one-creator/silverbullet:cc`。

→ 即「钉 digest 直拉」➜「vendor 源码 build」。**地基(notebook 纯 md)一字不变**,只换壳的构建方式。

## 换成别的壳
在本目录下加 `<shell>/`,compose 加对应服务**挂同一个 `/space`**(= `hermes-home/notebook`)。壳之间可并存或替换;notebook 地基不动。

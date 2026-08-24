# `team/` — Business Role 与领域经验

Team 是普通 Domain，唯一真相是用户积累的业务角色、技能、资源及其组合关系。它不再是其他
Domain 的注册中心，也不拥有 Agent Runtime 的安装器。

```text
team/
├── core/             Role / Skill / Resource / labels / selector / binding / hand
├── api.py            稳定业务读门
├── catalog_api.py    Resource catalog 读写门
├── resolver.py       selector/binding/Hand applicability 解析
├── ops/              机械校验与派生业务视图
├── team-ops/         team-builder 的治理工具箱
├── eval/             Team 交付物评测
└── reference/        外部参考材料，不进入 runtime package
```

## 保留的核心抽象

- Role / Skill / Resource；
- labels / selector / binding；
- `hand`：Business Role/Resource 对 Agent 生态的适用范围；
- Team 自己的 `team-builder` 管理语义。

`hand` 是静态 applicability，不是 Infra 中某台机器上的运行实例，也不描述目标安装路径。

## 已移出的职责

- System Profile policy/skill → `agent-profile/system/`；
- Business/System Profile release 编译 → `agent-profile/`；
- command workflow 与 lifecycle hook → `distribution/entrypoints/`、`distribution/lifecycle/`；
- CC/Codex/Hermes renderer、bundle、`oc`、install/sync/rollback → `distribution/`；
- Runner → `runner/` 独立 component。

数据流只有一个方向：

```text
Team Role ───────────────→ OC App Team/WorkItem domains
OC App runtime ──────────→ Capability Manifest ─→ Distribution endpoint registration
```

Distribution 不读 Team 源码，也不分发 Agent Profile 内容；它只读 OC App capability manifest，
为客户端安装同一个已鉴权 OC App endpoint 和 lifecycle adapter。

## 校验与发布

```bash
uv run python oc_app/domains/team/assets/team-ops/validate.py
uv run python oc_app/domains/team/assets/team-ops/check_doc_drift.py
uv run python oc_app/ops/compile_capability_manifest.py
uv run python distribution/package/build_release.py
```

Team 变更的产品生效路径是 `Team truth → OC App runtime → capability manifest → Distribution package → oc sync`。
Hermes/CC/Codex 只安装 OC App 连接配置；角色和源数据始终由 OC App 在运行时提供。

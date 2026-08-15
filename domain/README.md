# `domain/` — 一级公民公共协议

`domain/` 是元协议，不是保存全系统业务事实的母域。每个具体 Domain 在自己的 `model.py` / `manager.py`
声明对象、操作与 metadata，并派生出同一个目标无关 `DomainSurface`。

```text
Citizen / Document / Field / Store
Manager + DomainDefinition + OperationSpec + ContextProtocol
  → .gen/domain-surfaces.v2.json
     ├→ Brain SurfaceRegistry / McpClientManifest
     └→ Agent Profile System operator
```

`Manager.invoke()`、concrete Manager 继承关系和读写 decorator 是运行契约；Brain 负责 auth/scope/approval/
audit 绑定，Agent Profile 负责身份内容，Distribution 负责目标安装。具体 Domain 不得反向 import 这三层。

## v2 Surface

每个 Surface 只携带：

- Domain ref、title、summary 与 truth owner；
- object schema；
- operation ref、input/result schema、effect/risk/approval；
- resource ref、URI template、media type、visibility；
- 可选 OperatorSpec。

Hand、endpoint、target path、plugin/hook/command 和 secret 都不能进入 DomainSurface。

七个 object-model Domain 由 typed Manager 直接反射；Desk/Memory/Notebook 当前的小型声明适配也只进入 v2
catalog，v1 全局 capability catalog 与生成器已经退役。

```bash
python3 domain/ops/selftest_domain_kernel.py
python3 domain/ops/selftest_write_kinds.py
python3 domain/ops/selftest_context_protocol.py
python3 domain/tests/selftest_surface_v2.py
python3 domain/ops/compile-surfaces.py --check
```

新增 Domain 时先声明稳定 identity、truth 与 Manager/Provider，再让 `surface_compile/discover.py` 发现它；
不要手写 Brain tool 清单或 Team System Role。

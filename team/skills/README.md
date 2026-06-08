# team/skills/ — 本地策展 skill(monge-ai 专属)

放你自己写的、或从 `team/reference/*` 挑出改造的 skill。`team/build.sh` 在装完 source 的 skill 后,
把这里的 skill **叠加**进 `~/.hermes/skills/`(同名覆盖,本地优先)。

批量通用 skill 仍从 `team/reference/oh-my-hermes/skills/` 装(不在这里重复)。

## 计划
- `encoding-review.md` —— mongolist 的确定性校验门(mongol_code 往返 + HuffmanTranslit 无损断言 + r12a 黄金集 diff),配 `tools/validate_shaping.py`。

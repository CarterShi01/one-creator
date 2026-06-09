# team/eval — 路由命中率校准(promptfoo,最小造轮子)

> 目标:用 golden set `task → expected-role` 跑 cto 路由,得 **per-role precision/recall + 混淆矩阵**,校准 `routing.md` 的角色边界。
> **引擎=开源 [promptfoo](https://github.com/promptfoo/promptfoo)(MIT,本地)**,我们不自造 eval;这里只放**配置 + golden set + 两段适配 glue**。
> 结果渲染在 webui 的 **Team → Calibrate** 视图(读 `eval-summary.json`,混淆矩阵在前端算)。

## 分工(谁干什么)
| 环节 | 谁 | 文件 |
|---|---|---|
| 标注集 `task→expected_role` | 你维护(资产) | `golden.csv` |
| 把 cto 路由包成 provider | glue | `router_provider.py`(基线:routing.md 关键词;**TODO 换成调真实 Hermes cto 路由**) |
| 跑评测(分类断言 equals) | **promptfoo(OSS)** | `promptfooconfig.yaml` |
| promptfoo 结果 → 扁平 summary | glue(~20 行) | `summarize.py` |
| 渲染混淆矩阵/命中率 | webui Team→Calibrate | `eval-summary.json`(本目录;面板读它) |

## 跑一轮(你执行)
```bash
cd team/eval
npx promptfoo@latest eval -c promptfooconfig.yaml -o results.json   # OSS 引擎跑
python3 summarize.py results.json eval-summary.json                 # 转扁平给面板
npx promptfoo@latest view                                           # (可选)promptfoo 自带的逐用例 grid
```
然后 webui **Team → Calibrate** 即显示:总命中率 + per-role precision/recall/F1 + 混淆矩阵(off-diagonal = 该收紧的 routing.md 边界)。

## 注意
- `router_provider.py` 现为**基线**(用 `routing.md` 关键词路由),先让管线端到端跑通;真正校准前**把它换成调用真实 cto 路由**(Hermes API / 看板派发),这样评的才是真路由路径。
- 仓库里附带的 `eval-summary.json` 标了 `"sample": true`,只为让面板开箱有图;真跑后会被覆盖。
- golden set 是真正的资产:覆盖你怀疑会混的角色对(architect↔dev、qa↔dev、researcher↔market-researcher、marketing-lead↔content-writer…)。

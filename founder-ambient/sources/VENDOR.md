# founder-ambient 采集件钉子(vendor pins)

glue-only:采集层不自研，骑这 4 个开源采集件。按 OC 的 `/vendor/` 机制钉死——
**re-clone by commit，不改上游**（vendor/ 全 gitignored）。装：`scripts/install-sources.sh`。
钉子改动要同步改 `install-sources.sh`（两处一致，漂移即 bug）。

| 采集件 | 角色(哪层/哪 domain) | 上游 | 钉法 | 值 |
|---|---|---|---|---|
| **HPI** (karlicoss) | 通用人生数据底座(位置/健康/阅读/浏览) | `github.com/karlicoss/HPI` | git commit | `68e3ed123c3539d16949f49d8b42b1c44b8c1876` |
| **github-to-sqlite** (dogsheep) | workspaces:repo/commit/CI 健康 | `github.com/dogsheep/github-to-sqlite` | git commit | `eaef8ffd3f46be6c26062237ed88b4c2202a1c44` |
| **beancount** | portfolios:持仓/净值/敞口 | `github.com/beancount/beancount` | git commit | `a3cb3fd9f946d6213dd350fb87709a8ef198301d` |
| **ActivityWatch** | observed:本地活动/在席 lifelog | `github.com/ActivityWatch/activitywatch` | git commit | `930a9d509713e9f700d17018587b65945e31b01d` |

> 落地位置:`vendor/founder-ambient/<tool>/`。adapter(`scripts/adapters/<tool>.py`)经
> `Adapter.require_module/require_cli/require_path` 探测;缺账号/数据 → `NotConfigured` → refresh skip。
>
> 备选/扩展(同机制再加行即可):dogsheep 全家桶(healthkit/twitter/google-takeout-to-sqlite)、
> Khoj(RAG 索引层)、Monica(人际权威源)。

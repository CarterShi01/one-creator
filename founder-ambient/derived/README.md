# derived/ — 归约后的 ambient 状态(.amb 本体)

`scripts/refresh.py` 把 `../snapshots/` 的原始数据**归约**成这里的 `*.amb.yaml`，
每个文件校验对应 `../schemas/<entity>.schema.yaml`。这才是大脑/手消费的"物理世界当前状态"。

**本目录内容全部 gitignore**（真实数据，不进 GitHub）。
消费方式:MCP resource `amb://<domain>`（见 SCHEMA.md），过渡期直接读这些文件。

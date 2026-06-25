# snapshots/ — adapter 采来的原始快照

`sources/` 声明的采集件把**原始数据**落这里(HPI/dogsheep/beancount/ActivityWatch 的输出）。
然后 `scripts/refresh.py` 把它**归约**成 `../derived/*.amb.yaml`。

**本目录内容全部 gitignore**（真实数据，不进 GitHub）。raw→normalized 两段式来自 HPI/dogsheep 范式。

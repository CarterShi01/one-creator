# OC state growth

- State 目录：`/var/lib/contextoctopus/instance/data/oc/state`
- 实际采样间隔：68.256 秒（按要求提前结束等待）
- 第一次采集：`2026-11-25T18:03:56+08:00`
- 第二次采集：`2026-11-25T18:05:05+08:00`
- 说明：原定 30 分钟窗口在提前触发第二次快照时未能保留第一次内存快照；本报告使用随后立即固定的两次真实快照，不以当前数据冒充早先数据。
- 文件口径：递归统计普通文件的逻辑大小，不跟随符号链接
- 排名口径：每次按字节数降序（路径作为并列排序键）取前 50 个

## 第一次文件大小 Top 50

采集开始：`2026-11-25T18:03:56+08:00`<br>
采集完成：`2026-11-25T18:03:57+08:00`

| 排名 | 相对 `state/` 的路径 | 大小（字节） | 易读大小 |
| ---: | --- | ---: | ---: |
| 1 | `oc.db-wal` | 16777216 | 16.00 MiB |
| 2 | `oc.db` | 1097728 | 1.05 MiB |
| 3 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 544947 | 532.17 KiB |
| 4 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000001.json` | 518157 | 506.01 KiB |
| 5 | `graph/runtime.pre-0.4.23-10f00c903455/records/00000000000000000000/00000000000000000001.json` | 517519 | 505.39 KiB |
| 6 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000001.json` | 512298 | 500.29 KiB |
| 7 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000001.json` | 511180 | 499.20 KiB |
| 8 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000001.json` | 510375 | 498.41 KiB |
| 9 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488.1/records/00000000000000000000/00000000000000000001.json` | 496459 | 484.82 KiB |
| 10 | `graph/runtime.rejected-maintenance-seed-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 495327 | 483.72 KiB |
| 11 | `graph/runtime/records/00000000000000000000/00000000000000000001.json` | 439231 | 428.94 KiB |
| 12 | `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000001.json` | 436845 | 426.61 KiB |
| 13 | `graph/runtime.pre-0.4.25-1240dac322d7/records/00000000000000000000/00000000000000000001.json` | 420951 | 411.08 KiB |
| 14 | `oc.db-shm` | 32768 | 32.00 KiB |
| 15 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000032.json` | 1921 | 1.88 KiB |
| 16 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000035.json` | 1921 | 1.88 KiB |
| 17 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000038.json` | 1921 | 1.88 KiB |
| 18 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000041.json` | 1921 | 1.88 KiB |
| 19 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000032.json` | 1921 | 1.88 KiB |
| 20 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000035.json` | 1921 | 1.88 KiB |
| 21 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000029.json` | 1919 | 1.87 KiB |
| 22 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000029.json` | 1919 | 1.87 KiB |
| 23 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 24 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 25 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 26 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 27 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 28 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 29 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 30 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 31 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 32 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 33 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 34 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 35 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 36 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 37 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 38 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 39 | `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 40 | `graph/runtime/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 41 | `graph/runtime/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 42 | `graph/runtime/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 43 | `graph/runtime/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 44 | `graph/runtime/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 45 | `graph/runtime/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 46 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |
| 47 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000008.json` | 1913 | 1.87 KiB |
| 48 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |
| 49 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000008.json` | 1913 | 1.87 KiB |
| 50 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |

## 第二次文件大小 Top 50

釆集开始：`2026-11-25T18:05:05+08:00`<br>
采集完成：`2026-11-25T18:05:05+08:00`

| 排名 | 相对 `state/` 的路径 | 大小（字节） | 易读大小 |
| ---: | --- | ---: | ---: |
| 1 | `oc.db-wal` | 16777216 | 16.00 MiB |
| 2 | `oc.db` | 1097728 | 1.05 MiB |
| 3 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 544947 | 532.17 KiB |
| 4 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000001.json` | 518157 | 506.01 KiB |
| 5 | `graph/runtime.pre-0.4.23-10f00c903455/records/00000000000000000000/00000000000000000001.json` | 517519 | 505.39 KiB |
| 6 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000001.json` | 512298 | 500.29 KiB |
| 7 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000001.json` | 511180 | 499.20 KiB |
| 8 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000001.json` | 510375 | 498.41 KiB |
| 9 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488.1/records/00000000000000000000/00000000000000000001.json` | 496459 | 484.82 KiB |
| 10 | `graph/runtime.rejected-maintenance-seed-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 495327 | 483.72 KiB |
| 11 | `graph/runtime/records/00000000000000000000/00000000000000000001.json` | 439231 | 428.94 KiB |
| 12 | `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000001.json` | 436845 | 426.61 KiB |
| 13 | `graph/runtime.pre-0.4.25-1240dac322d7/records/00000000000000000000/00000000000000000001.json` | 420951 | 411.08 KiB |
| 14 | `oc.db-shm` | 32768 | 32.00 KiB |
| 15 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000032.json` | 1921 | 1.88 KiB |
| 16 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000035.json` | 1921 | 1.88 KiB |
| 17 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000038.json` | 1921 | 1.88 KiB |
| 18 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000041.json` | 1921 | 1.88 KiB |
| 19 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000032.json` | 1921 | 1.88 KiB |
| 20 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000035.json` | 1921 | 1.88 KiB |
| 21 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000029.json` | 1919 | 1.87 KiB |
| 22 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000029.json` | 1919 | 1.87 KiB |
| 23 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 24 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 25 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 26 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 27 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 28 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 29 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 30 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 31 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 32 | `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 33 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 34 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 35 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 36 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 37 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 38 | `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 39 | `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 40 | `graph/runtime/records/00000000000000000000/00000000000000000011.json` | 1916 | 1.87 KiB |
| 41 | `graph/runtime/records/00000000000000000000/00000000000000000014.json` | 1916 | 1.87 KiB |
| 42 | `graph/runtime/records/00000000000000000000/00000000000000000017.json` | 1916 | 1.87 KiB |
| 43 | `graph/runtime/records/00000000000000000000/00000000000000000020.json` | 1916 | 1.87 KiB |
| 44 | `graph/runtime/records/00000000000000000000/00000000000000000023.json` | 1916 | 1.87 KiB |
| 45 | `graph/runtime/records/00000000000000000000/00000000000000000026.json` | 1916 | 1.87 KiB |
| 46 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |
| 47 | `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000008.json` | 1913 | 1.87 KiB |
| 48 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |
| 49 | `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000008.json` | 1913 | 1.87 KiB |
| 50 | `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000005.json` | 1913 | 1.87 KiB |

## 文件大小差值

范围为两次 Top 50 的并集；按绝对变化量降序。新增文件的第一次大小、删除文件的第二次大小均按 0 计算。

| 相对 `state/` 的路径 | 第一次（字节） | 第二次（字节） | 差值（字节） | 差值（易读） |
| --- | ---: | ---: | ---: | ---: |
| `oc.db-wal` | 16777216 | 16777216 | +0 | +0 B |
| `oc.db` | 1097728 | 1097728 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 544947 | 544947 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000001.json` | 518157 | 518157 | +0 | +0 B |
| `graph/runtime.pre-0.4.23-10f00c903455/records/00000000000000000000/00000000000000000001.json` | 517519 | 517519 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000001.json` | 512298 | 512298 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000001.json` | 511180 | 511180 | +0 | +0 B |
| `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000001.json` | 510375 | 510375 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.8-6a624a187488.1/records/00000000000000000000/00000000000000000001.json` | 496459 | 496459 | +0 | +0 B |
| `graph/runtime.rejected-maintenance-seed-0eebfb4433f7/records/00000000000000000000/00000000000000000001.json` | 495327 | 495327 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000001.json` | 439231 | 439231 | +0 | +0 B |
| `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000001.json` | 436845 | 436845 | +0 | +0 B |
| `graph/runtime.pre-0.4.25-1240dac322d7/records/00000000000000000000/00000000000000000001.json` | 420951 | 420951 | +0 | +0 B |
| `oc.db-shm` | 32768 | 32768 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000032.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000035.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000038.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000041.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000032.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000035.json` | 1921 | 1921 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000029.json` | 1919 | 1919 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000029.json` | 1919 | 1919 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000014.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000017.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000020.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000023.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000026.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000014.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.17-68a7db6a8746/records/00000000000000000000/00000000000000000014.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000014.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000017.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000020.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000023.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.21-15a1ef46701f/records/00000000000000000000/00000000000000000026.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.5.4-af9d43d5cab9/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000011.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000014.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000017.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000020.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000023.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime/records/00000000000000000000/00000000000000000026.json` | 1916 | 1916 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000005.json` | 1913 | 1913 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-private.19-0eebfb4433f7/records/00000000000000000000/00000000000000000008.json` | 1913 | 1913 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000005.json` | 1913 | 1913 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.12-c6db6e21f0bc/records/00000000000000000000/00000000000000000008.json` | 1913 | 1913 | +0 | +0 B |
| `graph/runtime.pre-0.4.1-rc.8-6a624a187488/records/00000000000000000000/00000000000000000005.json` | 1913 | 1913 | +0 | +0 B |

## SQLite 每表行数

数据库按文件头识别；每个数据库在单个只读事务中依次执行 `COUNT(*)`。

### `oc.db`

| 表 | 第一次行数 | 第二次行数 | 差值 |
| --- | ---: | ---: | ---: |
| `area` | 0 | 0 | +0 |
| `automation_decision` | 0 | 0 | +0 |
| `automation_definition` | 0 | 0 | +0 |
| `automation_schedule` | 0 | 0 | +0 |
| `automation_schedule_run` | 0 | 0 | +0 |
| `automation_seat` | 0 | 0 | +0 |
| `automation_seat_intent` | 0 | 0 | +0 |
| `focus` | 0 | 0 | +0 |
| `goal` | 0 | 0 | +0 |
| `information_event` | 0 | 0 | +0 |
| `message` | 18 | 18 | +0 |
| `message_command_receipt` | 2 | 2 | +0 |
| `message_disposition` | 2 | 2 | +0 |
| `notification_subscription` | 0 | 0 | +0 |
| `oc_access_revision` | 1 | 1 | +0 |
| `oc_account_authority` | 1 | 1 | +0 |
| `oc_account_credential` | 7 | 7 | +0 |
| `oc_account_device` | 1 | 1 | +0 |
| `oc_account_identity` | 1 | 1 | +0 |
| `oc_account_identity_claim` | 1 | 1 | +0 |
| `oc_account_oauth_client` | 1 | 1 | +0 |
| `oc_account_oauth_code` | 1 | 1 | +0 |
| `oc_account_oauth_refresh` | 12 | 12 | +0 |
| `oc_account_session_revocation` | 0 | 0 | +0 |
| `oc_account_user` | 1 | 1 | +0 |
| `oc_authorization_authority` | 1 | 1 | +0 |
| `oc_authorization_import` | 0 | 0 | +0 |
| `oc_capability_assignment` | 1 | 1 | +0 |
| `oc_inbox` | 0 | 0 | +0 |
| `oc_outbox` | 0 | 0 | +0 |
| `oc_resident_report` | 0 | 0 | +0 |
| `oc_resident_reporter_binding` | 0 | 0 | +0 |
| `oc_resource_scope` | 3 | 3 | +0 |
| `oc_scope_membership` | 2 | 2 | +0 |
| `oc_storage_migration` | 50 | 50 | +0 |
| `oc_team_authority` | 1 | 1 | +0 |
| `oc_team_record` | 0 | 0 | +0 |
| `oc_tenant` | 1 | 1 | +0 |
| `project` | 1 | 1 | +0 |
| `project_knowledge_promotion` | 1 | 1 | +0 |
| `project_member` | 0 | 0 | +0 |
| `reconcile_operation_receipt` | 0 | 0 | +0 |
| `reconcile_plan` | 0 | 0 | +0 |
| `reconcile_run` | 3 | 3 | +0 |
| `record` | 49 | 49 | +0 |
| `sqlite_sequence` | 4 | 4 | +0 |
| `work_agent_presence` | 3 | 3 | +0 |
| `work_board` | 1 | 1 | +0 |
| `work_dispatch_control` | 0 | 0 | +0 |
| `work_task` | 24 | 24 | +0 |
| `work_task_comment` | 57 | 57 | +0 |
| `work_task_dependency` | 1 | 1 | +0 |
| `work_task_lease` | 24 | 24 | +0 |
| `work_task_lease_event` | 150 | 150 | +0 |
| `work_task_offer` | 0 | 0 | +0 |

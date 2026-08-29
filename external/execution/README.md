# External execution software

这里只说明 Prefect、Kanboard、Omnigent 外部软件事实。OC 的 WorkItem、claim、fencing、HITL、
complete/block 和 managed Session binding 语义归对应 owner Module；外部软件不反向解释 OC 业务。

- Prefect：durable flow attempt、retry、suspend/resume、checkpoint；
- Kanboard：Card 与 DAG；
- Omnigent：Agent Host、Harness、Session、terminal/files/transcript 和 Workbench。

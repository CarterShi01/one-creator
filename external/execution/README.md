# External execution software

这里只说明 Prefect/Kanboard 外部软件事实。OC 的 WorkItem、claim、fencing、HITL、complete/block
语义仍归 `oc_app/domains/work_execution`，Runner 只经 OC App REST 使用这些事实。

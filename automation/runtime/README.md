# Work automation runtime

This deployment owns only Prefect scheduling for automatic Kanboard Tasks.
It starts or rejoins Omnigent Sessions through `hands/task_sessions`; it does
not claim Cards, persist a second DAG, or provide the retired OC Runner API.

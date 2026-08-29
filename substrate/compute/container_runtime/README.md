# Container runtime substrate

This directory owns the shared host container-execution contract used by OC
App, Hermes, Hands, and Storage. It defines the capability boundary and recovery
expectations; it does not own product services or their compose fragments.

`ops/` composes owner-local service fragments for an environment. Docker engine
installation and host state remain machine operations, not product semantics.

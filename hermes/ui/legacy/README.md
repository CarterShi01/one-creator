# Retired UI and data contracts

All retired sources use `.txt` archive suffixes, not runnable UI entrypoints.
They must never receive runtime import exceptions. Before relocation, the
product import graph had no inbound runtime edges to the desktop ChatSurface,
MobileResidentChatSurface, query assistant API/queries, or Panel assistant relay.
Only those retired surfaces referenced assistant-state and the Assistant DTO.
The DTO remains here to preserve the legacy data contract. Product notebook CRUD,
Provider observations, messages, credentials, and session launch remain in OC.

Old aliases/imports in this archive describe historical dependencies only. They
are intentionally not resolved against OC or added to the independent UI build.
The live UI builds only main.tsx, transport.ts and vite.config.ts.
# M10 mobile parity matrix

The shared mobile acceptance contract is: stable five-entry navigation, correct list→detail/depth behavior, semantic
dense-data fallback, 44px controls, visible primary action with the virtual keyboard, no page-level horizontal scroll,
safe-area containment and an explicit Provider handoff.

| Product area | Mobile completion path | Dense/depth treatment | Automated evidence |
|---|---|---|---|
| Today | Attention item → evidence/action → triage receipt | focused item detail below index | desktop/mobile Axe + smoke |
| Assistant | Session → message/clarification → completion; Automation → preview → receipt | session trail collapses into conversation; bounded history | mobile Chat smoke + Axe |
| Workbench | Runtime resource → detail/write preview; Session → external Provider → Task | table scroll is contained; semantic resource rows and Provider handoff | 1000-resource smoke + mobile Axe |
| Space/Goals | Goal/Project index → object → material | mobile material nav and inline object detail | M5 journeys + mobile Axe |
| Project execution | Tasks → Task → Attempt/Session → Provider → Task | board becomes stacked lanes; intent graph keeps accessible index | 1000-node smoke + Task journey |
| Team/Infra | graph/index → object/action; finding → load-bearing detail | graph has keyboard index; dense Infra table is locally scrollable | 1000-node/200%-scale smoke + Axe |
| Knowledge | Memory/Notebook index → reader | hierarchy drill-in and full-width reader | reader journeys + mobile Axe |
| System | Connection issue/copy/revoke; Files read/trash; Health receipt; Architecture tree | semantic ledgers/trees and inline panels | write receipts + 1100-role stress + Axe |

All 25 product Surfaces have a mobile completion path. Installability, lifecycle, offline and navigation evidence is
tracked in `mobile-web-acceptance.md`; native iOS is outside the current platform scope.

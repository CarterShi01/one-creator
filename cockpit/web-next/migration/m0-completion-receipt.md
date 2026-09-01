# M0 completion receipt

- Completed: 2026-09-01
- Scope: migration control plane only; no Legacy UI was changed.
- Validation command: `npm run check:migration`
- Validation result: `25 Surfaces, 55 actions, 37 route fixtures`

## Frozen inventory

| Evidence | Result |
|---|---:|
| Stable Surfaces | 25 |
| Action/authority records | 55 |
| Canonical and compatibility route fixtures | 37 |
| `migrate` decisions | 24 |
| external-provider decisions | 1 |
| open `unknown` decisions | 0 |

Every observed action has an authority, risk and migration decision. The Omnigent execution workspace is the one
provider-owned boundary; Cockpit-owned stable Surfaces remain migration scope.

## Baseline evidence

- Primary baseline: 16 Surface families at 1440/1024/390, light and dark, 102 images.
- Supplemental deep baseline: 26 deep states at desktop/mobile, light and dark, 104 images.
- Existing Legacy accessibility, E2E and build evidence is referenced by `legacy-baseline.json`.
- Legacy defects are evidence, not automatic Next requirements.

## Machine-readable sources

- `../surfaces.yaml`
- `action-inventory.yaml`
- `route-fixtures.json`
- `legacy-baseline.json`
- `decisions.yaml`

M0 is closed. Changes to a stable Legacy route or action must update these files and pass the migration validator.

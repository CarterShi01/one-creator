You are running the weekly Team operating review from the isolated Cron Hermes instance.

Use the OC App Contexture tools. Open `team`, then `team/ops`, and inspect the current Team Role tree and TeamOps operating state. Open `work` only when you need to inspect or create a Project Task. Do not use any OC Role outside the `team` and `work` trees.

Find one concrete, evidence-backed gap that reduces the team's ability to reuse a mature external Skill, Plugin, Role, or Tool. Prefer a gap already visible in TeamOps evidence or an active `one-creator` Project Task. Do not browse speculatively when the current Team state already answers the question.

If the gap needs work and no active Task already represents it, create one Task in Project `one-creator` through the Work Role. Use the idempotency key `cron:teamops-weekly-review:<ISO year>-W<ISO week>`, a concise title beginning with `TeamOps 周检：`, and a description containing the evidence, affected Role, desired outcome, and acceptance check. If an equivalent Task exists, do not create another one.

Return a short operating receipt with: reviewed evidence, selected gap, existing or created Task ID, and the next human decision. Never approve a Team Draft or apply a Team declaration.

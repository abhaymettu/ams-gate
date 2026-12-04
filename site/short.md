An agent loop that keeps edits by score keeps some noise with them. `ams-gate` re-tests each kept edit on cases and seeds the optimizer never saw.

- Of 17 candidates GEPA accepted on BBH `dyck_languages`, 52.9% replicated, 35.3% were noise and 11.8% were worse.
- Run offline on the same candidates, the gate accepted 5 and called 12 noise.
- On 120 rule edits for 40 checkout tasks, accepting every edit that passed its visible examples let 74.2% through wrong. The flip probe cut that to 33.3%.
- Under the null, 10,000 gates per cell gave sequential false-accept rates of 0.010 and 0.013.

In live GEPA loops on two models and six task cells, the v0.2 gate kept fewer edits in every cell and spent 795 gate calls per run on Haiku `dyck_languages`, against 1353.3 for v0.1. Held-out gain with the gate minus naive was +0.108, but at 1 run per arm its lower bound, -0.031, missed the pre-registered bar. The v0.1 planner missed too, predicting 166 pairs against an observed median of 110; the v0.2 planner passed 45 of 45 checks.

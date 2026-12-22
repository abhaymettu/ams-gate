An agent loop that keeps edits by score keeps some noise with them. `ams-gate` re-tests each kept edit on cases and seeds the optimizer never saw.

- Of 17 candidates GEPA accepted on BBH `dyck_languages`, 52.9% replicated, 35.3% were noise and 11.8% were worse.
- Run offline on the same candidates, the gate accepted 5, all of which replicated. It called 12 noise, and 4 of those had replicated too. So it missed 4 of 9 real gains, and it turned away both worse edits.
- On 120 rule edits for 40 checkout tasks, accepting every edit that passed its visible examples let 74.2% through wrong. The flip probe cut that to 33.3%.
- In simulation it beat a naive loop, but at equal evaluation cost its final true score was 0.114 lower.

In live GEPA loops on two models and six task cells, the v0.2 gate kept fewer edits in every cell. Held-out gain with the gate minus naive was +0.108 at 1 run per arm, and its lower bound, -0.0311476, missed the bar of -0.03. Six of my 21 test arms failed outright, and a seventh passed 3 of its 5 checks.

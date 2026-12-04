When a self-improving agent loop keeps an edit because its score went up, how often did the edit help? `ams-gate` re-tests each edit on fresh cases and seeds the optimizer never saw.

- Of 17 candidates GEPA accepted on BBH `dyck_languages`, 52.9% replicated, 35.3% were noise and 11.8% were worse.
- Run offline on the same candidates, the gate accepted 5 and called 12 noise.
- On 120 rule edits for 40 checkout tasks, accepting every edit that passed its visible examples let 74.2% through wrong. The flip probe cut that to 33.3%.
- Under the null, 10,000 gates per cell gave sequential false-accept rates of 0.010 and 0.013.

Inside GEPA the gate did not raise held-out gain, 0.252 against 0.244 for naive GEPA over 3 runs per arm. Its planner also missed, predicting 166 pairs against an observed median of 110.

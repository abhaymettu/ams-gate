---
name: ams-gate
description: Use when this repo's self-improving loop (GEPA, Harness², hill-climb, any eval loop) accepts a
  candidate: gate that accept step with ams-gate so only gains that replicate on fresh cases are kept.
---

# ams-gate

1. Run `ams-gate doctor .` (missing? `uv tool install git+https://github.com/abhaymettu/ams-gate`) and read the plan it prints.
2. At each accept step it names, apply the one-line patch it prints there and change nothing else.
3. Run `ams-gate selftest`; it must exit 0.
4. Run this repo's own tests.
5. If any step fails, revert your patch.

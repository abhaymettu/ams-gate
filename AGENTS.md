<!-- ams-gate:begin -->
## ams-gate: keep only the gains that replicate

1. Run `ams-gate doctor .` (missing? `uv tool install git+https://github.com/abhaymettu/ams-gate`) and read the plan it prints.
2. At each accept step it names, apply the one-line patch it prints there and change nothing else.
3. Run `ams-gate selftest`; it must exit 0.
4. Run this repo's own tests.
5. If any step fails, revert your patch.
<!-- ams-gate:end -->

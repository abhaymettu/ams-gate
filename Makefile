# Exit test for the epic and for CI: `make verify`.
PY ?= .venv/bin/python
PARITY_FLAGS ?= --require-all
UV ?= uv

.PHONY: venv verify lint test selftest numbers parity sims sims-v03 mutants

venv:
	test -x $(PY) || $(UV) venv -q .venv
	$(UV) pip install -q --python $(PY) -e '.[dev,gepa,harness2]'

lint:
	$(PY) -m ruff check --exclude bench/design_time ams_gate tests bench report scripts

test:
	AMS_GATE_REQUIRE_HOSTS=1 $(PY) -m pytest -q -rs

selftest:
	$(PY) -m ams_gate.cli selftest

numbers:
	$(PY) -m report.render --check --require-all
	$(PY) -m report.figures --check

parity:
	$(PY) -m bench.parity $(PARITY_FLAGS)
	$(PY) -m bench.parity $(PARITY_FLAGS) --prescreen pass-all

mutants: venv
	$(PY) scripts/mutants.py

# v0.2 simulation arms, from a clean tree of the exit commit (each refuses a dirty tree)
sims:
	heavy-slot run -- $(PY) -m bench.n0v2
	heavy-slot run -- $(PY) -m bench.k1v2
	heavy-slot run -- $(PY) -m bench.s1v2
	heavy-slot run -- $(PY) -m bench.g2
	$(PY) -m bench.h1v2

# v0.3 simulation arms, from a clean tree of the exit commit
sims-v03:
	-heavy-slot run -- $(PY) -m bench.g1  # reported whatever it shows (STATEMENT-V03 ship rule)
	$(PY) -m bench.g8

verify: venv lint test selftest mutants numbers parity
	@echo "make verify: ok"

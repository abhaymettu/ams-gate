# Exit test for the epic and for CI: `make verify`.
PY ?= .venv/bin/python
UV ?= uv

.PHONY: venv verify lint test selftest numbers

venv:
	test -x $(PY) || $(UV) venv -q .venv
	$(UV) pip install -q --python $(PY) -e '.[dev,gepa,harness2]'

lint:
	$(PY) -m ruff check ams_gate tests bench report scripts

test:
	AMS_GATE_REQUIRE_HOSTS=1 $(PY) -m pytest -q -rs

selftest:
	$(PY) -m ams_gate.cli selftest

numbers:
	$(PY) -m report.render --check --require-all
	$(PY) -m report.figures --check

verify: venv lint test selftest numbers
	@echo "make verify: ok"

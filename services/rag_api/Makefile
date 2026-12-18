# Gate 3 end-to-end runs. PY must be a Python with the service dependencies (default: uv run with the groups e2e needs).
PY ?= uv run --frozen --group corpus --group forms-tools --group parse python

e2e-hkcp:
	PYTHONPATH=src $(PY) -m rag_api.forms.e2e --rules src/rag_api/forms/rules/hkcp_2026-2028_v1.json --source tests/data/hkcp_test_dossier_source.txt

.PHONY: e2e-hkcp

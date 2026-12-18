"""Put this directory on PYTHONPATH with COVERAGE_PROCESS_START set: every Python subprocess (API, worker, e2e) then writes its own coverage file."""
import coverage

coverage.process_startup()

.PHONY: help install demo test eval check lint serve ui sim clean docker

help:
	@echo "install   install the package in editable mode"
	@echo "demo      sync the sample tenant and print a briefing"
	@echo "test      run the full test suite (no credentials needed)"
	@echo "eval      run the evaluation suite"
	@echo "check     tests plus evaluation, the pre commit gate"
	@echo "serve     start the HTTP API on :8000"
	@echo "ui        open CK-CSOS Mission Control"
	@echo "sim       open the lifecycle simulator"
	@echo "clean     remove generated databases and caches"

install:
	pip install -e ".[dev]"

demo:
	python -m cxagent sync
	python -m cxagent brief
	python -m cxagent account ACC-1001

test:
	python -m unittest discover -s tests -t tests -p "test_*.py" -v

eval:
	python -m cxagent eval

check: test eval
	@echo "all checks passed"

lint:
	ruff check src tests || true

serve:
	python -m cxagent serve --port 8000

ui:
	@python -c "import webbrowser,pathlib; webbrowser.open(pathlib.Path('web/mission-control.html').resolve().as_uri())"

sim:
	@python -c "import webbrowser,pathlib; webbrowser.open(pathlib.Path('web/simulator.html').resolve().as_uri())"

clean:
	rm -f data/*.db data/*.db-wal data/*.db-shm
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

docker:
	docker compose up --build

UV ?= uv
export UV_CACHE_DIR ?= $(CURDIR)/.local/uv-cache
RUN = $(UV) run --locked
.DEFAULT_GOAL := run
.PHONY: run install test serve dashboard seed dataset quality benchmark lint docker

install:
	$(UV) sync --locked
run:
	$(RUN) python -m scripts.demo
test:
	$(RUN) python -m pytest -q
serve:
	$(RUN) python -m scripts.local serve
dashboard:
	$(RUN) python -m scripts.local dashboard
seed:
	$(RUN) python -m scripts.local seed
dataset:
	$(RUN) python -m scripts.generate
quality:
	$(RUN) python -m scripts.quality --output reports/quality.json
benchmark:
	$(RUN) python -m scripts.benchmark --output reports/benchmark.json
lint:
	$(RUN) ruff check src scripts tests dashboard
docker:
	docker compose run --build --rm demo


.PHONY: setup run test help

setup:           # Install dependencies
	uv sync

run:             # Run the load test
	uv run main.py

test:            # Run unit tests (no DB required)
	uv run python -m unittest test_main -v

help:            # Show this help
	@grep -E '^[a-zA-Z_-]+:.*#' Makefile | sort | \
		awk '{printf "  %-10s %s\n", $$1, $$2}'

.PHONY: test frontend-check verify

test:
	python -m pytest

frontend-check:
	npm --prefix frontend run lint
	npm --prefix frontend run build

verify: test frontend-check

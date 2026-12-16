PYTHON ?= python3

.PHONY: check validate test package clean

## check: run everything CI runs
check: validate test package

## validate: skill format, file references and privacy scan
validate:
	$(PYTHON) tools/validate_skill.py

## test: unit tests for the scripts and tools
test:
	$(PYTHON) -m unittest discover -s tests -v

## package: build dist/<skill>.skill for every skill folder (without config.md)
package:
	$(PYTHON) tools/package_skill.py

clean:
	rm -rf dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

all: docs test

# documentation, as the Documentation workflow builds it (pdoc reads the docstrings)
docs: .venv
	.venv/bin/python3 -m pip install --upgrade pdoc .
	.venv/bin/pdoc mymodule -o $@

# fast tests with coverage (settings in pyproject.toml)
test: .venv
	.venv/bin/python3 -m pip install -e . pytest pytest-cov
	.venv/bin/python3 -m pytest --cov

# MANIFEST.md covers every tracked file
manifest:
	python3 .github/check_manifest.py

# DATAMODEL.json and DATAMODEL.md from the registered classes
datamodel: .venv
	.venv/bin/python3 -m pip install -e .
	.venv/bin/python3 .github/datamodel.py

.venv:
	python3.12 -m venv .venv
	.venv/bin/python3 -m pip install --upgrade pip

.PHONY: all docs test manifest datamodel

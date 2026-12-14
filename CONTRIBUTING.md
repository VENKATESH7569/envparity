# Contributing to envparity

Thanks for helping! The project is intentionally small and dependency-free.

## Setup

```bash
git clone https://github.com/mohamedkorsane/envparity
cd envparity
PYTHONPATH=src python -m unittest discover -s tests -v
```

Python 3.9+ and the standard library only. No virtualenv needed for the tests.

## Design rules

- Keep `parser.py` pure (text in, dataclasses out) and free of I/O.
- Every new check gets a stable `code` (used in JSON and tests), a clear message with line number when available, and a test.
- Anything that reads files belongs in `cli.py`.
- Do not add runtime dependencies.

## Good first issues

- Add `.envparity.toml` for per-project ignore lists and required patterns.
- Add `--fix` that appends missing keys with empty values (never touches existing lines).
- Add an `envparity` GitHub Action wrapper.
- Add Arabic README translation.
- Improve Windows path handling and add tests for it.

## Commit messages

Short imperative subject (`add duplicate-key line numbers`), optional body explaining why.

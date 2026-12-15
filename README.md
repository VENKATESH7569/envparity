# envparity

**Your `.env` and `.env.example` drift apart. envparity catches it before a deploy does.**

[![CI](https://github.com/mohamedkorsane/envparity/actions/workflows/ci.yml/badge.svg)](https://github.com/mohamedkorsane/envparity/actions/workflows/ci.yml)
[![PyPI-ready](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)
[![Zero dependencies](https://img.shields.io/badge/dependencies-0-146c43.svg)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-146c43.svg)](LICENSE)

`envparity` compares your local `.env` with the committed `.env.example` and tells you — with line numbers and CI-friendly exit codes — when:

- a variable is **missing** from `.env` but required by the template,
- a variable exists in `.env` but is **undocumented** in the template,
- a key is **duplicated**,
- a value is **empty** where the template expects one,
- the file has **syntax problems** (bad names, unclosed quotes, `KEY VALUE` without `=`, CRLF),
- the **example file contains what looks like a real secret**,
- and more.

No dependencies, no network calls, no config file required.

## Install

```bash
pipx install git+https://github.com/mohamedkorsane/envparity
# or
pip install git+https://github.com/mohamedkorsane/envparity
```

From a checkout: `pip install .` (or run `PYTHONPATH=src python -m envparity ...`).

## Usage

```bash
# compare .env against .env.example (auto-detected)
envparity check

# CI mode: warnings fail the build, extra keys are errors
envparity check --strict --no-extra

# check several environments against the same template
envparity check --env .env --env .env.staging

# machine-readable / GitHub Actions annotations
envparity check --json
envparity check --github

# create a safe template from a real .env (values blanked)
envparity init --dry-run
envparity init            # writes .env.example, refuses to overwrite without --force
```

### Append missing keys

Use `envparity check --fix --dry-run` to preview counts without changing files.
The preview keeps the normal check exit status. Run `envparity check --fix`
to append empty placeholders in template order and check the resulting files.
Existing lines and values stay untouched. Fill in the placeholders yourself.
Empty values still trigger warnings and can fail `--strict`. The `--fix`
option cannot be combined with `--json`.

### Example

```
$ envparity check
.env vs .env.example
  ✖ DATABASE_URL: present in .env.example (line 4) but missing from .env
  ✖ API_TOKEN: looks like a real secret is stored in the example file — replace it with a placeholder
  ⚠ DEBUG: in .env (line 9) but not documented in .env.example
  ⚠ REDIS_URL: empty in .env (line 12)
  · 2 errors, 2 warnings
```

Exit codes: **0** clean, **1** drift found, **2** usage or I/O error.

## pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/mohamedkorsane/envparity
    rev: v1.0.0
    hooks:
      - id: envparity
```

## GitHub Actions

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with: { python-version: "3.13" }
- run: pip install git+https://github.com/mohamedkorsane/envparity
- run: envparity check --github
```

`--github` prints `::error file=.env,line=7::…` annotations, so the failure shows up directly on the diff.

## What is checked

| Check | Severity | Notes |
| --- | --- | --- |
| Key in template but missing from env | error | Reports the template line number |
| Key in env but absent from template | warning (error with `--no-extra`) | Undocumented configuration is how drift starts |
| Duplicate key | error | Shows both line numbers |
| Empty value where the template has one | warning | Fails with `--strict` |
| Invalid variable name / line without `=` | error | |
| Unclosed quotes | error | |
| Real-looking secret in `.env.example` | error | Placeholders (`changeme`, `your-…`, `<…>`, …) are allowed |
| Unquoted value with spaces | warning | |
| CRLF line endings / BOM | warning | |

## Python API

```python
from envparity import check_files, check_texts, parse_env

report = check_files(".env.example", ".env", strict=True)
print(report.ok, report.exit_code, report.missing, report.extra)
for issue in report.errors:
    print(issue.line, issue.message)
```

## Why another dotenv tool?

Most dotenv linters parse values and enforce style. envparity focuses on the failure mode that actually breaks deployments and leaks credentials: **the contract between the template and the real file**. It is deliberately small (one parser, one comparison), has no runtime dependencies, and is safe to run on every commit.

## Development

```bash
git clone https://github.com/mohamedkorsane/envparity
cd envparity
PYTHONPATH=src python -m unittest discover -s tests -v   # 20 tests, stdlib only
```

CI runs the suite on Python 3.9, 3.11 and 3.13.

## Roadmap

- `.envparity.toml` for per-project rules (ignore lists, required-value patterns)
- SARIF output for GitHub code scanning
- Shell completion

Ideas and PRs welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and the [`good first issue`](https://github.com/mohamedkorsane/envparity/labels/good%20first%20issue) label.

## License

[MIT](LICENSE) © mohamedkorsane

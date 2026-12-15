# Changelog

## Unreleased

- Add check --fix and its dry-run preview for missing keys.

## [1.0.0] — 2026-12-14

### Added
- `envparity check` comparing one or more env files against `.env.example` (auto-detects `.env.sample`, `.env.template`, `example.env`).
- Detects missing keys, undocumented extra keys, duplicates (with both line numbers), empty values, invalid names/lines, unterminated quotes, unquoted spaces, CRLF, BOM, and real-looking secrets committed to the example file.
- `envparity init` that generates a safe `.env.example` with values blanked, with `--dry-run` and overwrite protection.
- `--json`, `--github` annotations, `--strict`, `--no-extra`, `--quiet` and `--no-color` modes.
- pre-commit hook definition (`.pre-commit-hooks.yaml`).
- 20 standard-library tests; CI on Python 3.9, 3.11, 3.13.

[1.0.0]: https://github.com/mohamedkorsane/envparity/releases/tag/v1.0.0

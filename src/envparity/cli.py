# SPDX-License-Identifier: MIT
"""Command line interface for envparity."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from .parser import (
    Report,
    check_files,
    init_example,
    iter_example_candidates,
    parse_env,
)

VERSION = "1.0.0"


def _supports_color(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


class Painter:
    def __init__(self, enabled: bool):
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def error(self, text: str) -> str:
        return self._wrap("31", text)

    def warn(self, text: str) -> str:
        return self._wrap("33", text)

    def ok(self, text: str) -> str:
        return self._wrap("32", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)


def _find_example(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    for candidate in iter_example_candidates():
        if os.path.exists(candidate):
            return candidate
    return None


def _render(report: Report, paint: Painter, *, quiet: bool = False, github: bool = False) -> None:
    if github:
        for issue in report.errors + report.warnings:
            level = "error" if issue in report.errors else "warning"
            loc = f"file={report.env.path}"
            if issue.line:
                loc += f",line={issue.line}"
            print(f"::{level} {loc}::{issue.message}")
        return

    print(f"{paint.dim(report.env.path)} vs {paint.dim(report.example.path)}")
    if not report.errors and not report.warnings:
        print(f"  {paint.ok('✔')} no drift detected")
        return
    for issue in report.errors:
        print(f"  {paint.error('✖')} {issue.message}")
    if not quiet:
        for issue in report.warnings:
            print(f"  {paint.warn('⚠')} {issue.message}")
    summary = []
    if report.errors:
        summary.append(f"{len(report.errors)} error{'s' if len(report.errors) != 1 else ''}")
    if report.warnings and not quiet:
        summary.append(f"{len(report.warnings)} warning{'s' if len(report.warnings) != 1 else ''}")
    if summary:
        print(f"  {paint.dim('· ' + ', '.join(summary))}")


def _append_missing(path: str, keys: list[str]) -> None:
    """Append placeholders without translating or rewriting existing bytes."""
    with open(path, "rb") as source:
        original = source.read()
    match = re.search(rb"\r\n|\r|\n", original)
    newline = match.group() if match else b"\n"
    prefix = b"" if not original or original.endswith((b"\n", b"\r")) else newline
    lines = [b"# Added by envparity", *(key.encode("utf-8") + b"=" for key in keys)]
    with open(path, "ab") as target:
        target.write(prefix + newline.join(lines) + newline)


def cmd_check(args: argparse.Namespace) -> int:
    paint = Painter(_supports_color(sys.stdout) and not args.no_color)

    example_path = _find_example(args.example)
    if not example_path:
        print(
            "envparity: no example file found (looked for .env.example, .env.sample, .env.template).\n"
            "Create one with `envparity init`, or pass --example FILE.",
            file=sys.stderr,
        )
        return 2
    if not os.path.exists(example_path):
        print(f"envparity: example file not found: {example_path}", file=sys.stderr)
        return 2

    env_paths = args.env or [".env"]
    reports: list[Report] = []
    for env_path in env_paths:
        if not os.path.exists(env_path):
            print(f"envparity: env file not found: {env_path}", file=sys.stderr)
            return 2
        try:
            report = check_files(example_path, env_path, strict=args.strict, allow_extra=not args.no_extra)
            if args.fix:
                count = len(report.missing)
                if count and not args.dry_run:
                    _append_missing(env_path, report.missing)
                    report = check_files(example_path, env_path, strict=args.strict, allow_extra=not args.no_extra)
                action = "would append" if args.dry_run else "appended"
                print(f"{env_path}: {action} {count} empty key(s)")
            reports.append(report)
        except OSError as exc:
            print(f"envparity: {exc}", file=sys.stderr)
            return 2

    if args.json:
        payload = reports[0].as_dict() if len(reports) == 1 else [r.as_dict() for r in reports]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for index, report in enumerate(reports):
            if index:
                print()
            _render(report, paint, quiet=args.quiet, github=args.github)

    return 0 if all(r.ok for r in reports) else 1


def cmd_init(args: argparse.Namespace) -> int:
    env_path = args.env or ".env"
    out_path = args.out or ".env.example"
    if not os.path.exists(env_path):
        print(f"envparity: env file not found: {env_path}", file=sys.stderr)
        return 2
    try:
        with open(env_path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"envparity: {exc}", file=sys.stderr)
        return 2

    parsed = parse_env(text, env_path)
    if parsed.errors:
        print(f"envparity: {env_path} has syntax errors; fix them first:", file=sys.stderr)
        for issue in parsed.errors:
            print(f"  line {issue.line}: {issue.message}", file=sys.stderr)
        return 1

    body = init_example(parsed)
    if args.dry_run:
        sys.stdout.write(body)
        return 0
    if os.path.exists(out_path) and not args.force:
        print(f"envparity: {out_path} already exists (use --force to overwrite)", file=sys.stderr)
        return 2
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(body)
    count = len({e.key for e in parsed.entries})
    print(f"wrote {out_path} with {count} key{'s' if count != 1 else ''} (values blanked)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envparity",
        description="Catch .env drift before it breaks a deploy.",
        epilog="Exit codes: 0 clean, 1 drift found, 2 usage or I/O error.",
    )
    parser.add_argument("--version", action="version", version=f"envparity {VERSION}")
    parser.add_argument("--no-color", action="store_true", help="disable coloured output")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="compare env file(s) against the example template")
    check.add_argument("--example", metavar="FILE", help="template to compare against (default: .env.example)")
    check.add_argument(
        "--env",
        metavar="FILE",
        action="append",
        help="env file to check (repeatable, default: .env)",
    )
    check.add_argument("--fix", action="store_true", help="append missing keys with empty values")
    check.add_argument("--dry-run", action="store_true", help="preview --fix without writing")
    check.add_argument("--strict", action="store_true", help="treat warnings as failures")
    check.add_argument("--no-extra", action="store_true", help="treat keys missing from the example as errors")
    check.add_argument("--json", action="store_true", help="machine-readable output")
    check.add_argument("--github", action="store_true", help="emit GitHub Actions error/warning annotations")
    check.add_argument("-q", "--quiet", action="store_true", help="hide warnings")
    check.set_defaults(func=cmd_check)

    init = sub.add_parser("init", help="create a safe .env.example from a real .env (values blanked)")
    init.add_argument("--env", metavar="FILE", help="source env file (default: .env)")
    init.add_argument("--out", metavar="FILE", help="output template (default: .env.example)")
    init.add_argument("--force", action="store_true", help="overwrite an existing template")
    init.add_argument("--dry-run", action="store_true", help="print the template instead of writing it")
    init.set_defaults(func=cmd_init)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.func is cmd_check:
        if args.fix and args.json:
            parser.error("--fix cannot be combined with --json")
        if args.dry_run and not args.fix:
            parser.error("check --dry-run requires --fix")
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

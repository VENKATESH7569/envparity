# SPDX-License-Identifier: MIT
"""Parse dotenv files and compare them for drift.

Zero dependencies, Python 3.9+.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SECRET_RE = re.compile(
    r"(SECRET|PASSWORD|PASSWD|TOKEN|API[_-]?KEY|PRIVATE[_-]?KEY|CREDENTIAL|ACCESS[_-]?KEY|AUTH)",
    re.IGNORECASE,
)
PLACEHOLDER_RE = re.compile(
    r"^(|changeme|change-me|your[-_].*|x{3,}|<.*>|\$\{.*\}|example|placeholder|todo|dummy|"
    r"insert[-_].*|replace[-_].*|sk-xxx.*|\.\.\.)$",
    re.IGNORECASE,
)


@dataclass
class Issue:
    code: str
    message: str
    line: int | None = None
    key: str | None = None

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "line": self.line, "key": self.key}


@dataclass
class Entry:
    key: str
    value: str
    line: int
    quoted: bool = False
    exported: bool = False


@dataclass
class ParsedFile:
    path: str
    entries: list[Entry] = field(default_factory=list)
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)

    @property
    def keys(self) -> list[str]:
        return [e.key for e in self.entries]

    def by_key(self) -> dict[str, Entry]:
        out: dict[str, Entry] = {}
        for e in self.entries:
            out.setdefault(e.key, e)
        return out


def _parse_value(raw: str, line_no: int, result: ParsedFile, key: str) -> str:
    value = raw.strip()
    if value[:1] in ('"', "'"):
        quote = value[0]
        chars: list[str] = []
        i = 1
        closed = False
        while i < len(value):
            ch = value[i]
            if ch == "\\" and quote == '"' and i + 1 < len(value):
                nxt = value[i + 1]
                chars.append({"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(nxt, nxt))
                i += 2
                continue
            if ch == quote:
                closed = True
                i += 1
                break
            chars.append(ch)
            i += 1
        if not closed:
            result.errors.append(Issue("unterminated-quote", f"{key}: unterminated {quote} quote", line_no, key))
        trailing = value[i:].strip()
        if trailing and not trailing.startswith("#"):
            result.warnings.append(Issue("trailing-garbage", f"{key}: unexpected text after closing quote", line_no, key))
        return "".join(chars)

    # Unquoted: an inline comment starts with " #" (dotenv convention).
    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    if " " in value or "\t" in value:
        result.warnings.append(
            Issue("unquoted-spaces", f"{key}: value contains spaces; quote it to be safe", line_no, key)
        )
    return value


def parse_env(text: str, path: str = ".env", *, example: bool = False) -> ParsedFile:
    """Parse dotenv text into entries plus syntax errors and warnings.

    ``example=True`` additionally flags real-looking secrets stored in a
    template file.
    """
    result = ParsedFile(path=path)
    if text.startswith("\ufeff"):
        text = text[1:]
    if "\r\n" in text:
        result.warnings.append(Issue("crlf", "file uses CRLF line endings (git may show every line as changed)"))

    seen: dict[str, Entry] = {}

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        exported = False
        body = stripped
        if body.startswith("export "):
            exported = True
            body = body[len("export "):].lstrip()

        if "=" not in body:
            result.errors.append(Issue("invalid-line", f"expected KEY=VALUE, got: {stripped[:40]!r}", line_no))
            continue

        key_part, value_part = body.split("=", 1)
        if key_part != key_part.strip():
            result.warnings.append(Issue("whitespace-around-key", "whitespace between key and '='", line_no, key_part.strip()))

        key = key_part.strip()
        if not KEY_RE.match(key):
            result.errors.append(Issue("invalid-key", f"invalid variable name: {key!r}", line_no, key))
            continue

        value = _parse_value(value_part, line_no, result, key)
        entry = Entry(key=key, value=value, line=line_no, quoted=value_part.strip()[:1] in ('"', "'"), exported=exported)

        if key in seen:
            first = seen[key]
            result.errors.append(
                Issue("duplicate-key", f"{key}: defined twice (lines {first.line} and {line_no})", line_no, key)
            )
            continue
        seen[key] = entry
        result.entries.append(entry)

        if not value:
            result.warnings.append(Issue("empty-value", f"{key}: empty value", line_no, key))
        elif example and SECRET_RE.search(key) and not PLACEHOLDER_RE.match(value):
            result.errors.append(
                Issue(
                    "secret-in-example",
                    f"{key}: looks like a real secret is stored in the example file — replace it with a placeholder",
                    line_no,
                    key,
                )
            )

    return result


@dataclass
class Report:
    example: ParsedFile
    env: ParsedFile
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    strict: bool = False

    @property
    def ok(self) -> bool:
        return not self.errors and not (self.strict and self.warnings)

    @property
    def exit_code(self) -> int:
        return 0 if self.ok else 1

    def as_dict(self) -> dict:
        return {
            "example": self.example.path,
            "env": self.env.path,
            "ok": self.ok,
            "missing": self.missing,
            "extra": self.extra,
            "empty": self.empty,
            "errors": [i.as_dict() for i in self.errors],
            "warnings": [i.as_dict() for i in self.warnings],
        }


def compare(example: ParsedFile, env: ParsedFile, *, strict: bool = False, allow_extra: bool = True) -> Report:
    """Compare an env file against its example template."""
    report = Report(example=example, env=env, strict=strict)
    report.errors.extend(example.errors)
    report.warnings.extend(example.warnings)
    report.errors.extend(env.errors)
    report.warnings.extend(env.warnings)

    example_keys = example.by_key()
    env_keys = env.by_key()

    for key, entry in example_keys.items():
        if key not in env_keys:
            report.missing.append(key)
            report.errors.append(
                Issue(
                    "missing-key",
                    f"{key}: present in {example.path} (line {entry.line}) but missing from {env.path}",
                    entry.line,
                    key,
                )
            )

    for key, entry in env_keys.items():
        if key not in example_keys:
            report.extra.append(key)
            issue = Issue(
                "extra-key",
                f"{key}: in {env.path} (line {entry.line}) but not documented in {example.path}",
                entry.line,
                key,
            )
            if allow_extra:
                report.warnings.append(issue)
            else:
                report.errors.append(issue)
        elif entry.value == "" and example_keys[key].value != "":
            report.empty.append(key)
            report.warnings.append(Issue("empty-value", f"{key}: empty in {env.path} (line {entry.line})", entry.line, key))

    return report


def init_example(env: ParsedFile) -> str:
    """Build a safe .env.example body from a real env file (values blanked)."""
    lines = [
        "# Generated by `envparity init` — safe to commit.",
        "# Fill in placeholders, never real secrets.",
        "",
    ]
    seen: set[str] = set()
    for entry in env.entries:
        if entry.key in seen:
            continue
        seen.add(entry.key)
        lines.append(f"{entry.key}=")
    return "\n".join(lines) + "\n"


def check_texts(example_text: str, env_text: str, *, example_path: str = ".env.example", env_path: str = ".env",
                strict: bool = False, allow_extra: bool = True) -> Report:
    example = parse_env(example_text, example_path, example=True)
    env = parse_env(env_text, env_path)
    return compare(example, env, strict=strict, allow_extra=allow_extra)


def check_files(example_path: str, env_path: str, *, strict: bool = False, allow_extra: bool = True) -> Report:
    with open(example_path, "r", encoding="utf-8") as fh:
        example_text = fh.read()
    with open(env_path, "r", encoding="utf-8") as fh:
        env_text = fh.read()
    return check_texts(
        example_text,
        env_text,
        example_path=example_path,
        env_path=env_path,
        strict=strict,
        allow_extra=allow_extra,
    )


def iter_example_candidates() -> Iterable[str]:
    yield from (".env.example", ".env.sample", ".env.template", "example.env")

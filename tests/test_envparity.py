# SPDX-License-Identifier: MIT
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)

from envparity import check_texts, compare, init_example, parse_env  # noqa: E402

SAMPLE = """\
# App config
DEBUG=true
DATABASE_URL=postgres://localhost/app
SECRET_KEY=
export API_TOKEN="abc def"
"""


class ParseTests(unittest.TestCase):
    def test_basic_parsing(self):
        parsed = parse_env(SAMPLE, ".env")
        self.assertEqual(parsed.errors, [])
        keys = {e.key: e for e in parsed.entries}
        self.assertEqual(keys["DEBUG"].value, "true")
        self.assertEqual(keys["API_TOKEN"].value, "abc def")
        self.assertTrue(keys["API_TOKEN"].quoted)
        self.assertTrue(keys["API_TOKEN"].exported)
        self.assertIn("empty-value", {w.code for w in parsed.warnings})

    def test_invalid_line_and_key(self):
        parsed = parse_env("JUSTTEXT\n1BAD=x\n", ".env")
        self.assertEqual([e.code for e in parsed.errors], ["invalid-line", "invalid-key"])

    def test_duplicate_key_reports_both_lines(self):
        parsed = parse_env("A=1\nB=2\nA=3\n", ".env")
        dup = [e for e in parsed.errors if e.code == "duplicate-key"]
        self.assertEqual(len(dup), 1)
        self.assertIn("lines 1 and 3", dup[0].message)

    def test_unterminated_quote(self):
        parsed = parse_env('A="oops\n', ".env")
        self.assertIn("unterminated-quote", {e.code for e in parsed.errors})

    def test_secret_in_example_is_an_error(self):
        parsed = parse_env("API_TOKEN=supersecret123\n", ".env.example", example=True)
        self.assertIn("secret-in-example", {e.code for e in parsed.errors})

    def test_placeholders_are_allowed_in_example(self):
        parsed = parse_env(
            "API_TOKEN=changeme\nDB_PASSWORD=\nPRIVATE_KEY=your-key-here\n",
            ".env.example",
            example=True,
        )
        self.assertEqual(parsed.errors, [])

    def test_unquoted_spaces_warn(self):
        parsed = parse_env("GREETING=hello world\n", ".env")
        self.assertIn("unquoted-spaces", {w.code for w in parsed.warnings})

    def test_crlf_warns(self):
        parsed = parse_env("A=1\r\nB=2\r\n", ".env")
        self.assertIn("crlf", {w.code for w in parsed.warnings})

    def test_bom_is_ignored(self):
        parsed = parse_env("\ufeffA=1\n", ".env")
        self.assertEqual(parsed.entries[0].key, "A")


class CompareTests(unittest.TestCase):
    def test_clean_pair(self):
        example = "DEBUG=true\nDATABASE_URL=\nSECRET_KEY=\nAPI_TOKEN=\n"
        report = check_texts(example, SAMPLE)
        self.assertTrue(report.ok)
        self.assertEqual(report.exit_code, 0)
        self.assertEqual(report.missing, [])

    def test_missing_extra_and_empty(self):
        example = "A=1\nB=2\nC=3\n"
        env = "A=10\nB=\nD=4\n"
        report = check_texts(example, env)
        self.assertFalse(report.ok)
        self.assertEqual(report.missing, ["C"])
        self.assertEqual(report.extra, ["D"])
        self.assertEqual(report.empty, ["B"])
        codes = {e.code for e in report.errors}
        self.assertIn("missing-key", codes)
        self.assertIn("empty-value", {w.code for w in report.warnings})

    def test_strict_promotes_warnings_to_failure(self):
        report = check_texts("A=1\n", "A=1\nB=2\n", strict=True)
        self.assertTrue(report.errors == [])
        self.assertFalse(report.ok)
        self.assertEqual(report.exit_code, 1)

    def test_no_extra_turns_extra_into_error(self):
        report = compare(
            parse_env("A=1\n", ".env.example", example=True),
            parse_env("A=1\nB=2\n", ".env"),
            allow_extra=False,
        )
        self.assertEqual(report.extra, ["B"])
        self.assertIn("extra-key", {e.code for e in report.errors})

    def test_init_example_blanks_values_and_dedupes(self):
        parsed = parse_env("A=secret\nB=2\nA=3\n", ".env")
        body = init_example(parsed)
        self.assertIn("A=\n", body)
        self.assertNotIn("real-secret", body)
        self.assertEqual(body.count("A="), 1)


def run_cli(args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC
    env.pop("NO_COLOR", None)
    env["NO_COLOR"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "envparity", *args],
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.write(".env.example", "A=1\nB=2\n")
        self.write(".env", "A=1\nB=2\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, body):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            fh.write(body)

    def test_fix_preserves_bytes_and_appends_only_missing_keys(self):
        self.write(".env.example", "A=1\nB=template_value\nC=3\n")
        path = Path(self.dir) / ".env"
        for newline in (b"\r\n", b"\n"):
            for ending in (newline, b""):
                with self.subTest(newline=newline, ending=ending):
                    original = b"# keep" + newline + b"A=local_value" + ending
                    path.write_bytes(original)
                    result = run_cli(["check", "--fix"], self.dir)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("appended 2", result.stdout)
                    self.assertNotIn("template_value", result.stdout + result.stderr)
                    expected = newline.join([b"# keep", b"A=local_value", b"# Added by envparity", b"B=", b"C=", b""])
                    self.assertEqual(path.read_bytes(), expected)
                    again = run_cli(["check", "--fix"], self.dir)
                    self.assertIn("appended 0", again.stdout)
                    self.assertEqual(path.read_bytes(), expected)

    def test_fix_preview_and_incompatible_flags_do_not_write(self):
        path = Path(self.dir) / ".env"
        path.write_bytes(b"")
        result = run_cli(["check", "--fix", "--dry-run"], self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("would append 2", result.stdout)
        for flags in (["--fix", "--json"], ["--dry-run"]):
            self.assertEqual(run_cli(["check", *flags], self.dir).returncode, 2)
        self.assertEqual(path.read_bytes(), b"")

    def test_clean_check(self):
        result = run_cli(["check"], self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no drift", result.stdout)

    def test_drift_exits_1_and_json(self):
        self.write(".env", "A=1\nC=3\n")
        result = run_cli(["check", "--json"], self.dir)
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        self.assertEqual(data["missing"], ["B"])
        self.assertEqual(data["extra"], ["C"])

    def test_github_annotations(self):
        self.write(".env", "A=1\n")
        result = run_cli(["check", "--github"], self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("::error", result.stdout)
        self.assertIn("missing", result.stdout)

    def test_missing_example_is_usage_error(self):
        os.remove(os.path.join(self.dir, ".env.example"))
        result = run_cli(["check"], self.dir)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no example file", result.stderr)

    def test_init_dry_run_and_write(self):
        self.write(".env", "TOKEN=real-secret\nNAME=app\n")
        dry = run_cli(["init", "--dry-run"], self.dir)
        self.assertEqual(dry.returncode, 0)
        self.assertIn("TOKEN=", dry.stdout)
        self.assertNotIn("real-secret", dry.stdout)

        written = run_cli(["init", "--out", "template.env"], self.dir)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "template.env")))

        again = run_cli(["init", "--out", "template.env"], self.dir)
        self.assertEqual(again.returncode, 2)
        self.assertIn("already exists", again.stderr)

    def test_version(self):
        result = run_cli(["--version"], self.dir)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("envparity 1.0.0"))


if __name__ == "__main__":
    unittest.main()

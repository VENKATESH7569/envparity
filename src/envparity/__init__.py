# SPDX-License-Identifier: MIT
"""envparity — catch .env drift before it breaks a deploy."""
from .parser import (
    Entry,
    Issue,
    ParsedFile,
    Report,
    check_files,
    check_texts,
    compare,
    init_example,
    parse_env,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "Entry",
    "Issue",
    "ParsedFile",
    "Report",
    "check_files",
    "check_texts",
    "compare",
    "init_example",
    "parse_env",
]

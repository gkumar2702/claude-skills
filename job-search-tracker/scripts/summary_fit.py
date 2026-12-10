#!/usr/bin/env python3
"""Check whether a resume summary fits a character and line budget.

The line count is an estimate: the text is word-wrapped at --line-width
characters, an average for the resume's font and column width. Calibrate it
once by measuring a summary whose PDF line count you know. The PDF export is
the final check.

Exit codes: 0 = fits, 1 = too long.
"""

from __future__ import annotations

import argparse
import sys
import textwrap


def measure(text: str, line_width: int) -> tuple[int, int]:
    """Return (character count, estimated line count) for one paragraph."""
    text = " ".join(text.split())
    lines = textwrap.wrap(text, width=line_width, break_long_words=False) if text else []
    return len(text), len(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("text", nargs="?", help="summary text; read from stdin if omitted")
    parser.add_argument("--max-chars", type=int, default=620)
    parser.add_argument("--max-lines", type=int, default=8)
    parser.add_argument("--line-width", type=int, default=80,
                        help="average characters per rendered line (default 80)")
    args = parser.parse_args(argv)

    text = args.text if args.text is not None else sys.stdin.read()
    chars, lines = measure(text, args.line_width)

    over = []
    if chars > args.max_chars:
        over.append(f"{chars - args.max_chars} characters over")
    if lines > args.max_lines:
        over.append(f"{lines - args.max_lines} line(s) over")

    print(f"{chars} characters (limit {args.max_chars}), "
          f"about {lines} lines at {args.line_width} per line (limit {args.max_lines})")
    if over:
        print("TOO LONG: " + ", ".join(over))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

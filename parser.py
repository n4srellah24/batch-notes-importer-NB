from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParseStats:
    line_count: int
    max_columns: int
    skipped_empty_lines: int


def parse_delimited_text(text: str, separator: str) -> tuple[list[list[str]], ParseStats]:
    if not separator:
        raise ValueError("separator must not be empty")

    rows: list[list[str]] = []
    skipped_empty_lines = 0
    max_columns = 0

    for raw_line in text.splitlines():
        if not raw_line.strip():
            skipped_empty_lines += 1
            continue
        columns = raw_line.split(separator)
        rows.append(columns)
        max_columns = max(max_columns, len(columns))

    return rows, ParseStats(
        line_count=len(rows),
        max_columns=max_columns,
        skipped_empty_lines=skipped_empty_lines,
    )

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    from .batch_content import BatchContentBlock, merge_field_content
except ImportError:  # pragma: no cover - supports direct local test execution
    from batch_content import BatchContentBlock, merge_field_content

try:
    from anki.notes import Note
except ImportError:  # pragma: no cover - unit tests run outside Anki
    Note = None


@dataclass(frozen=True)
class ImportResult:
    created: int
    skipped_empty: int
    failed_rows: list[tuple[int, str]]
    ignored_extra_columns: bool


def build_note_fields(
    field_names: list[str],
    row: list[str],
    blocks: Iterable[BatchContentBlock],
) -> dict[str, str]:
    grouped_blocks: dict[str, list[BatchContentBlock]] = defaultdict(list)
    for block in blocks:
        grouped_blocks[block.field_name].append(block)

    result: dict[str, str] = {}
    for index, field_name in enumerate(field_names):
        initial_value = row[index] if index < len(row) else ""
        result[field_name] = merge_field_content(initial_value, grouped_blocks.get(field_name, []))
    return result


def copy_images_to_media(col, image_paths: list[str]) -> list[str]:
    copied_names: list[str] = []
    for image_path in image_paths:
        copied_names.append(col.media.add_file(str(Path(image_path))))
    return copied_names


def create_notes(
    col,
    note_type_id: int,
    deck_id: int,
    field_names: list[str],
    rows: list[list[str]],
    tags: list[str],
    blocks: list[BatchContentBlock],
    skipped_empty: int,
    ignored_extra_columns: bool,
    progress_callback=None,
) -> ImportResult:
    if Note is None:
        raise RuntimeError("Anki APIs unavailable outside Anki runtime")

    model = col.models.get(note_type_id)
    failed_rows: list[tuple[int, str]] = []
    created = 0

    materialized_blocks: list[BatchContentBlock] = []
    for block in blocks:
        if block.content_type == "images":
            copied_names = copy_images_to_media(col, list(block.payload))
            materialized_blocks.append(
                BatchContentBlock(
                    field_name=block.field_name,
                    content_type="images",
                    payload=copied_names,
                )
            )
            continue
        materialized_blocks.append(block)

    for row_index, row in enumerate(rows, start=1):
        try:
            note = Note(col, model)
            fields = build_note_fields(field_names, row, materialized_blocks)
            for field_name, value in fields.items():
                note[field_name] = value
            if tags:
                note.tags.extend(tags)
            note.model()["did"] = deck_id
            result = col.add_note(note, deck_id)
            if result is None:
                failed_rows.append((row_index, "Anki rejected note creation"))
                continue
            created += 1
        except Exception as exc:  # pragma: no cover - exercised inside Anki
            failed_rows.append((row_index, str(exc)))
        if progress_callback is not None:
            progress_callback(row_index, len(rows))

    return ImportResult(
        created=created,
        skipped_empty=skipped_empty,
        failed_rows=failed_rows,
        ignored_extra_columns=ignored_extra_columns,
    )

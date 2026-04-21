from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class BatchContentBlock:
    field_name: str
    content_type: str
    payload: str | list[str]
    position: str = "after"


def _render_payload(block: BatchContentBlock) -> str:
    if block.content_type in {"text", "html"}:
        return str(block.payload)
    if block.content_type == "images":
        return "".join(f'<img src="{name}">' for name in block.payload)
    raise ValueError(f"unsupported content type: {block.content_type}")


def merge_field_content(initial_value: str, blocks: Sequence[BatchContentBlock]) -> str:
    rendered_blocks: list[tuple[str, str]] = []
    for block in blocks:
        rendered = _render_payload(block)
        if not rendered:
            continue
        rendered_blocks.append((block.position, rendered))

    if not rendered_blocks:
        return initial_value

    if not initial_value:
        return "<br><br>".join(rendered for _, rendered in rendered_blocks)

    before_parts = [rendered for position, rendered in rendered_blocks if position == "before"]
    after_parts = [rendered for position, rendered in rendered_blocks if position != "before"]

    parts: list[str] = []
    if before_parts:
        parts.append("<br><br>".join(before_parts))
    parts.append(initial_value)
    if after_parts:
        parts.append("<br><br>".join(after_parts))
    return "<br><br>".join(parts)

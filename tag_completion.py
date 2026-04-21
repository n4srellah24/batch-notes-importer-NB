from __future__ import annotations


def current_tag_fragment(text: str, cursor_pos: int) -> tuple[int, int, str]:
    left = text[:cursor_pos]
    right = text[cursor_pos:]

    start = left.rfind(" ") + 1
    right_space = right.find(" ")
    if right_space == -1:
        end = len(text)
    else:
        end = cursor_pos + right_space

    return start, end, text[start:end]


def apply_tag_completion(text: str, cursor_pos: int, completion: str) -> tuple[str, int]:
    start, end, _fragment = current_tag_fragment(text, cursor_pos)
    before = text[:start]
    after = text[end:]
    suffix = "" if after.startswith(" ") or not after else " "
    completed = f"{before}{completion}{suffix}{after}"
    new_cursor = len(before) + len(completion) + len(suffix)
    return completed, new_cursor

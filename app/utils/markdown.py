"""Small Markdown cleanup helpers for generated article output."""

from __future__ import annotations

import re

# A heading marker glued to the end of a paragraph, e.g. "Text. ### Scope".
# Markdown only recognizes ATX headings at the start of a line.
_INLINE_HEADING_SPLIT = re.compile(r"[ \t]+(?=#{2,6}[ \t]+)")


def normalize_markdown(content: str) -> str:
    """Put inline ATX headings onto their own lines without touching fenced code."""
    lines = content.split("\n")
    output: list[str] = []
    fence: str | None = None

    for line in lines:
        stripped = line.lstrip()

        if fence is not None:
            output.append(line)
            if stripped.startswith(fence):
                fence = None
            continue

        opening = re.match(r"^(```+|~~~+)", stripped)
        if opening:
            fence = opening.group(1)
            output.append(line)
            continue

        if (
            re.match(r"^\s{0,3}#{1,6}[ \t]", line)
            or line.startswith("    ")
            or line.startswith("\t")
        ):
            output.append(line)
            continue

        parts = _INLINE_HEADING_SPLIT.split(line)
        if len(parts) > 1:
            output.append(parts[0].rstrip())
            for part in parts[1:]:
                output.append("")
                output.append(part.strip())
        else:
            output.append(line)

    return "\n".join(output)

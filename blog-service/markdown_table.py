"""Pipe tables for the shared Blog Markdown renderer."""

import re
from dataclasses import dataclass, field


INDENTED = re.compile(r"^(?: {4}| {0,3}\t)")
RULE_CHARACTERS = re.compile(r"[\t :|\-]+")
ALIGNMENT = re.compile(r"(:?)-+(:?)")
ALIGNMENTS = {("", ""): "", (":", ""): "left", (":", ":"): "center", ("", ":"): "right"}
MAX_PADDED_CELLS = 524_288


def split_row(line):
    text = line.strip()
    cells, cell = [], []
    escaped = False
    for char in text:
        if char == "|" and not escaped:
            cells.append("".join(cell).strip())
            cell.clear()
        else:
            if char == "|" and escaped:
                cell.pop()
            cell.append(char)
        escaped = char == "\\" and not escaped
    has_separator = bool(cells)
    if cell or not cells:
        cells.append("".join(cell).strip())
    if text.startswith("|"):
        cells.pop(0)
    return cells, has_separator


@dataclass
class PipeTable:
    headings: list[str]
    alignments: list[str]
    rows: list[list[str]] = field(default_factory=list)
    padded_cells: int = 0

    @classmethod
    def open(cls, header, delimiter):
        if not RULE_CHARACTERS.fullmatch(delimiter) or INDENTED.match(header) or INDENTED.match(delimiter):
            return None
        headings, header_has_separator = split_row(header)
        rules, rule_has_separator = split_row(delimiter)
        if not (header_has_separator or rule_has_separator) or not headings or len(headings) != len(rules):
            return None
        matches = [ALIGNMENT.fullmatch(rule) for rule in rules]
        if not all(matches):
            return None
        return cls(headings, [ALIGNMENTS[match.groups()] for match in matches])

    def add_row(self, line):
        if INDENTED.match(line):
            return False
        cells, _ = split_row(line)
        if not cells:
            return False
        width = len(self.headings)
        padding = max(0, width - len(cells))
        # Bound the expansion of short rows as in cmark-gfm.
        if self.padded_cells + padding > MAX_PADDED_CELLS:
            return False
        self.padded_cells += padding
        self.rows.append(cells[:width] + [""] * padding)
        return True

    def render(self, inline):
        def row(cells, tag, attributes=""):
            columns = []
            for cell, alignment in zip(cells, self.alignments):
                align = f' data-align="{alignment}"' if alignment else ""
                columns.append(f"<{tag}{attributes}{align}>{inline(cell)}</{tag}>")
            return "<tr>" + "".join(columns) + "</tr>"

        head = "<thead>" + row(self.headings, "th", ' scope="col"') + "</thead>"
        body = "<tbody>" + "".join(row(cells, "td") for cells in self.rows) + "</tbody>" if self.rows else ""
        return '<div class="markdown-table" role="region" aria-label="표" tabindex="0"><table>' + head + body + "</table></div>"

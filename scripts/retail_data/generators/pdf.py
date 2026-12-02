"""A minimal one-page PDF writer with a real text layer (so pdfplumber and any PDF reader can extract it).

No dependencies. Used for the synthetic supplier delivery notes.
"""
from __future__ import annotations


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _ascii(text) -> str:
    return _esc(str(text).encode("ascii", "replace").decode("ascii"))


def write_text_pdf(path: str, lines: list[str], table: tuple[list[str], list[list]] | None = None) -> None:
    """Write `lines` top to bottom on one A4 page, Helvetica 11pt (ASCII), then an optional ruled
    `table` = (headers, rows) below them. The table has real grid lines, so pdfplumber finds it and
    LakeLogic's document extraction maps its columns to contract fields by header name."""
    content = ["BT", "/F1 11 Tf", "14 TL", "50 790 Td"]
    for line in lines:
        content.append(f"({_ascii(line)}) Tj T*")
    content.append("ET")
    if table:
        headers, rows = table
        col_w, row_h, x0 = 160, 20, 50
        top = 790 - 14 * len(lines) - 10
        n_rows = len(rows) + 1
        width = col_w * len(headers)
        content.append("0.5 w")
        for r in range(n_rows + 1):  # horizontal rules
            y = top - r * row_h
            content.append(f"{x0} {y} m {x0 + width} {y} l S")
        for c in range(len(headers) + 1):  # vertical rules
            x = x0 + c * col_w
            content.append(f"{x} {top} m {x} {top - n_rows * row_h} l S")
        for r, cells in enumerate([headers] + [[str(v) for v in row] for row in rows]):
            for c, cell in enumerate(cells):
                content.append(f"BT /F1 10 Tf {x0 + c * col_w + 6} {top - r * row_h - 14} Td ({_ascii(cell)}) Tj ET")
    stream = "\n".join(content).encode("ascii")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as fh:
        fh.write(bytes(out))

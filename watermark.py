"""Add diagonal watermark text to PDF files."""

import argparse
import io
import sys
from pathlib import Path

from reportlab.lib.colors import Color
from reportlab.pdfbase import pdfmetrics as _pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont as _UnicodeCIDFont
from reportlab.pdfgen import canvas as rl_canvas
import pypdf

WATERMARK_TEXT = "Confidential"
_CJK_FONT = "STSong-Light"
_cjk_font_registered = False


def _ensure_cjk_font() -> None:
    global _cjk_font_registered
    if not _cjk_font_registered:
        _pdfmetrics.registerFont(_UnicodeCIDFont(_CJK_FONT))
        _cjk_font_registered = True


def _create_watermark_page(width: float, height: float, text: str) -> io.BytesIO:
    """Return an in-memory single-page PDF containing only the watermark."""
    packet = io.BytesIO()
    c = rl_canvas.Canvas(packet, pagesize=(width, height))

    c.saveState()
    c.setFillColor(Color(0, 0, 0, alpha=0.15))

    # Scale font so the text spans roughly half the shorter dimension
    font_size = min(width, height) / 5
    if any(ord(ch) > 127 for ch in text):
        _ensure_cjk_font()
        font_name = _CJK_FONT
    else:
        font_name = "Helvetica-Bold"
    c.setFont(font_name, font_size)

    # Translate to page centre, rotate 45°, draw centred string
    c.translate(width / 2, height / 2)
    c.rotate(45)
    c.drawCentredString(0, 0, text)

    c.restoreState()
    c.save()

    packet.seek(0)
    return packet


def add_watermark(
    input_path: str | Path,
    text: str = WATERMARK_TEXT,
    output_path: str | Path | None = None,
) -> Path:
    """Stamp *text* as a diagonal watermark on every page of *input_path*.

    The output file is placed next to the input and named <stem>_wm.pdf unless
    *output_path* is specified explicitly.  Returns the output path.
    """
    input_path = Path(input_path)
    if output_path is None:
        output_path = input_path.parent / (input_path.stem + "_wm" + input_path.suffix)
    else:
        output_path = Path(output_path)

    reader = pypdf.PdfReader(input_path)
    writer = pypdf.PdfWriter()

    for page in reader.pages:
        # Respect each page's own dimensions (handles mixed-size PDFs)
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)

        wm_packet = _create_watermark_page(width, height, text)
        wm_page = pypdf.PdfReader(wm_packet).pages[0]

        page.merge_page(wm_page)
        writer.add_page(page)

    with open(output_path, "wb") as f:
        writer.write(f)

    return output_path


def _run_web_server() -> None:
    import uvicorn
    from server import app  # noqa: PLC0415 — delayed import keeps CLI dependency-free
    print("Web server started at http://localhost:5050")
    uvicorn.run(app, host="127.0.0.1", port=5050)


def main() -> None:
    if not sys.argv[1:]:
        _run_web_server()
        return

    parser = argparse.ArgumentParser(
        description="Add a diagonal watermark to one or more PDF files."
    )
    parser.add_argument("files", nargs="+", metavar="FILE", help="Input PDF file(s)")
    parser.add_argument(
        "--text",
        default=WATERMARK_TEXT,
        metavar="TEXT",
        help=f"Watermark text (default: {WATERMARK_TEXT!r})",
    )
    args = parser.parse_args()

    for path in args.files:
        out = add_watermark(path, text=args.text)
        print(f"Saved: {out}")


if __name__ == "__main__":
    main()

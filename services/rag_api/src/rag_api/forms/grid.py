"""Page pictures with a labelled point grid, so staff can read overlay coordinates (card B9-F2-A).

    PYTHONPATH=src uv run --group forms-tools python -m rag_api.forms.grid --pdf <file> --out <dir>

Writes <dir>/page-<n>.png at 144 dpi, a line every 36 points, labelled in points from the lower-left corner of the
crop box. A rotated page prints {"code":"page_rotated","page":n} on stderr: its labels do not match the PDF's own
coordinates. Exit 0, or 1 for an unreadable file or bad arguments.
"""

import argparse
import json
import sys
from pathlib import Path

DPI_SCALE = 2  # 72 points per inch * 2 = 144 dpi
STEP = 36


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2
        raise ValueError(f"{message}. Run with --help for usage.")


def draw_grid(image, width: float, height: float) -> None:
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    for p in range(0, int(width) + 1, STEP):
        x = p * DPI_SCALE
        draw.line([(x, 0), (x, image.height)], fill=(220, 40, 40), width=1)
        draw.text((x + 2, 2), str(p), fill=(220, 40, 40))
    for p in range(0, int(height) + 1, STEP):
        y = image.height - p * DPI_SCALE
        draw.line([(0, y), (image.width, y)], fill=(40, 40, 220), width=1)
        draw.text((2, y - 11), str(p), fill=(40, 40, 220))


def main(argv: list[str] | None = None) -> int:
    parser = Parser(prog="rag_api.forms.grid", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    try:
        args = parser.parse_args(argv)
        try:
            import pypdfium2 as pdfium  # forms-tools group only: imported here so --help works without it
        except ImportError as error:
            raise ValueError("pypdfium2 is not installed: run with `uv run --group forms-tools`") from error
        try:
            document = pdfium.PdfDocument(args.pdf.read_bytes())
            args.out.mkdir(parents=True, exist_ok=True)
            for n in range(1, len(document) + 1):
                page = document[n - 1]
                if page.get_rotation():
                    print(json.dumps({"code": "page_rotated", "page": n}), file=sys.stderr)
                width, height = page.get_size()
                image = page.render(scale=DPI_SCALE).to_pil().convert("RGB")
                draw_grid(image, width, height)
                image.save(args.out / f"page-{n}.png")
        except pdfium.PdfiumError as error:
            raise ValueError(f"cannot read {args.pdf}: {error}") from error
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

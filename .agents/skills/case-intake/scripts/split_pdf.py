#!/usr/bin/env python3
"""
Split a PDF into fixed-size batches (default: 4 pages) and compute SHA-256
for the `case-intake` skill. Zero OCR library dependencies.

Requirements:
    pip install pypdf
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def split_pdf(
    pdf_path: Path,
    out_dir: Path,
    batch_size: int,
    render_png: bool = False,
) -> dict:
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'pypdf'. Install with: pip install -r requirements.txt"
        ) from exc

    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ValueError(f"PDF contains 0 pages: {pdf_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = pdf_path.stem
    batches = []

    for start_idx in range(0, total_pages, batch_size):
        end_idx = min(start_idx + batch_size, total_pages)  # 0-based exclusive
        start_page = start_idx + 1  # 1-based inclusive
        end_page = end_idx          # 1-based inclusive

        batch_name = f"{stem}_p{start_page:03d}-{end_page:03d}.pdf"
        batch_path = out_dir / batch_name

        writer = PdfWriter()
        for page_i in range(start_idx, end_idx):
            writer.add_page(reader.pages[page_i])

        with batch_path.open("wb") as out_f:
            writer.write(out_f)

        entry = {
            "batch_index": len(batches) + 1,
            "file": str(batch_path),
            "start_page": start_page,
            "end_page": end_page,
            "page_count": end_page - start_page + 1,
        }

        if render_png:
            png_prefix = out_dir / f"{stem}_p{start_page:03d}-{end_page:03d}_img"
            subprocess.run(
                ["pdftoppm", "-png", "-r", "200", str(batch_path), str(png_prefix)],
                check=True,
                capture_output=True,
            )
            entry["png_files"] = sorted(
                str(p) for p in out_dir.glob(f"{png_prefix.name}-*.png")
            )

        batches.append(entry)

    return {
        "source_file": pdf_path.name,
        "stem": stem,
        "sha256": sha256_file(pdf_path),
        "total_pages": total_pages,
        "batch_size": batch_size,
        "batches": batches,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Split a legal PDF into N-page batches for verbatim multimodal transcription."
    )
    parser.add_argument("pdf", type=Path, help="Path to source PDF file")
    parser.add_argument(
        "--batch-size", type=int, default=4, help="Pages per batch (default: 4)"
    )
    parser.add_argument(
        "--out-dir", type=Path, required=True, help="Output directory for temporary batches"
    )
    parser.add_argument(
        "--render-png",
        action="store_true",
        help="Also render pages to 200 DPI PNG images via pdftoppm",
    )
    args = parser.parse_args()

    try:
        manifest = split_pdf(args.pdf, args.out_dir, args.batch_size, args.render_png)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

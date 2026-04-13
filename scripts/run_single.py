"""
Process a single CEQA comment letter PDF.

Usage:
    python scripts/run_single.py path/to/letter.pdf [--output output/]
"""
import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.bracketer import bracket_letter


async def main():
    parser = argparse.ArgumentParser(description="Bracket a CEQA comment letter PDF")
    parser.add_argument("pdf_path", help="Path to the PDF file")
    parser.add_argument(
        "--output", "-o", default="output/", help="Output directory (default: output/)"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    pdf_path = Path(args.pdf_path)
    if not pdf_path.exists():
        print(f"Error: File not found: {pdf_path}")
        sys.exit(1)

    print(f"\nProcessing: {pdf_path.name}")
    print("=" * 60)

    result = await bracket_letter(str(pdf_path))

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{pdf_path.stem}_bracketed.json"

    with open(out_file, "w") as f:
        json.dump(result.model_dump(), f, indent=2)

    print(f"\nResults for: {result.filename}")
    print(f"  Multi-commenter: {result.is_multi_commenter}")
    print(f"  Letter type: {result.letter_type}")
    print(f"  Total comments: {result.total_comments}")
    print(f"  Notes: {result.processing_notes}")
    print()

    for c in result.comments:
        print(f"  [{c.comment_id}] ({c.confidence}) {c.topic_guess}")
        print(f"    Page {c.page} | Label: {c.section_label}")
        print(f"    Summary: {c.comment_summary}")
        print(f"    Text: {c.text[:150]}...")
        print()

    print(f"Output saved to: {out_file}")


if __name__ == "__main__":
    asyncio.run(main())

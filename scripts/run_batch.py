"""
Process all CEQA comment letter PDFs in a directory.

Usage:
    python scripts/run_batch.py samples/tests_letters/ --output output/
    python scripts/run_batch.py samples/examples/ --output output/examples/
"""
import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.bracketer import bracket_letter


async def process_one(pdf_path: Path, out_dir: Path) -> dict:
    print(f"\n{'='*60}")
    print(f"Processing: {pdf_path.name}")
    print(f"{'='*60}")

    try:
        result = await bracket_letter(str(pdf_path))

        out_file = out_dir / f"{pdf_path.stem}_bracketed.json"
        with open(out_file, "w") as f:
            json.dump(result.model_dump(), f, indent=2)

        print(f"  ✓ {result.total_comments} comments extracted")
        print(f"  Multi-commenter: {result.is_multi_commenter}")
        print(f"  Saved to: {out_file}")

        return {
            "file": pdf_path.name,
            "status": "success",
            "total_comments": result.total_comments,
            "is_multi_commenter": result.is_multi_commenter,
        }
    except Exception as e:
        print(f"  ✗ Error: {e}")
        return {"file": pdf_path.name, "status": "error", "error": str(e)}


async def main():
    parser = argparse.ArgumentParser(
        description="Batch process CEQA comment letter PDFs"
    )
    parser.add_argument("input_dir", help="Directory containing PDF files")
    parser.add_argument(
        "--output", "-o", default="output/", help="Output directory (default: output/)"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    input_dir = Path(args.input_dir)
    if not input_dir.is_dir():
        print(f"Error: Not a directory: {input_dir}")
        sys.exit(1)

    pdfs = sorted(input_dir.glob("*.pdf"))
    if not pdfs:
        print(f"No PDF files found in {input_dir}")
        sys.exit(1)

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Found {len(pdfs)} PDF(s) in {input_dir}")
    print(f"Output directory: {out_dir}")

    summaries = []
    for pdf in pdfs:
        summary = await process_one(pdf, out_dir)
        summaries.append(summary)

    summary_file = out_dir / "batch_summary.json"
    with open(summary_file, "w") as f:
        json.dump(summaries, f, indent=2)

    print(f"\n{'='*60}")
    print("BATCH SUMMARY")
    print(f"{'='*60}")
    total_comments = 0
    for s in summaries:
        status = "✓" if s["status"] == "success" else "✗"
        count = s.get("total_comments", 0)
        total_comments += count
        print(f"  {status} {s['file']}: {count} comments")
    print(f"\nTotal: {total_comments} comments across {len(summaries)} files")
    print(f"Summary saved to: {summary_file}")


if __name__ == "__main__":
    asyncio.run(main())

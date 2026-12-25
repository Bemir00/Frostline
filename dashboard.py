"""Build a self-contained temperature report from a local sensor export."""
import argparse
import csv
import json
from pathlib import Path

from monitor import analyze

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "data" / "coolers.csv"


def build(source, threshold=7, duration=10, max_gap=6):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        data = analyze(csv.DictReader(stream, strict=True), threshold, duration, max_gap)
    if not data["readings"]:
        raise ValueError("No valid readings. Check the CSV with monitor.py.")
    data.update(source=source.name, threshold=threshold, duration=duration, max_gap=max_gap,
                sample=source.resolve() == SAMPLE)
    # A device name can contain a closing script tag.
    payload = json.dumps(data, allow_nan=False).replace("<", r"\u003c")
    return (HERE / "template.html").read_text(encoding="utf-8").replace("<!--DATA-->", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, default=SAMPLE, nargs="?")
    parser.add_argument("--threshold", type=float, default=7, help="Temperature limit in Celsius")
    parser.add_argument("--duration", type=float, default=10, help="Minutes above the limit")
    parser.add_argument("--max-gap", type=float, default=6, help="Largest allowed interval in minutes")
    parser.add_argument("--output", type=Path, default=HERE / "report.html")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html" or args.output.resolve() in (
        args.source.resolve(), HERE / "template.html"
    ):
        parser.error("Choose an HTML output separate from the input and template.")
    try:
        page = build(args.source, args.threshold, args.duration, args.max_gap)
        args.output.write_text(page, encoding="utf-8")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Report error: {error}\n")
    print(f"Open {args.output.resolve()}")


if __name__ == "__main__":
    main()

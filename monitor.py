"""Replay synthetic café sensor logs. Limits are illustrative, not food safety advice."""
import argparse
import csv
import json
import re
from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime, timezone
from math import isfinite


def parse_reading(row):
    if not isinstance(row, Mapping) or None in row:
        raise ValueError("Expected one value per column")
    device = row.get("device")
    if not isinstance(device, str) or not device.strip():
        raise ValueError("Missing device ID")
    try:
        stamp = row.get("timestamp").strip()
        if not re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:[0-5]\d)", stamp):
            raise ValueError
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        moment = moment.astimezone(timezone.utc)
    except (AttributeError, TypeError, ValueError, OverflowError) as error:
        raise ValueError("Expected an ISO timestamp with a time zone") from error
    try:
        temp = float(row.get("temp_c"))
        if not isfinite(temp) or isinstance(row["temp_c"], bool):
            raise ValueError
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Expected a finite temperature in Celsius") from error
    return device.strip(), moment, temp


def analyze(rows, threshold=7, duration=10, max_gap=6):
    """Replay readings per device. All durations are in minutes and times are UTC."""
    for name, value in (("threshold", threshold), ("duration", duration), ("max_gap", max_gap)):
        if type(value) not in (int, float) or not isfinite(value):
            raise ValueError(f"{name} must be a finite number")
        if name != "threshold" and value <= 0:
            raise ValueError(f"{name} must be positive")
    if isinstance(rows, csv.DictReader):
        names = rows.fieldnames or []
        if not {"device", "timestamp", "temp_c"}.issubset(names) or len(names) != len(set(names)):
            raise ValueError("CSV needs unique headers including device, timestamp and temp_c")
    if rows is None or isinstance(rows, (str, bytes, Mapping)):
        raise ValueError("Expected a sequence of readings")

    readings = defaultdict(dict)
    issues = []
    duplicates = invalid = 0
    for number, row in enumerate(rows, start=2):
        try:
            device, moment, temp = parse_reading(row)
        except ValueError as error:
            issues.append([number, str(error)])
            invalid += 1
            continue
        if moment in readings[device]:
            if readings[device][moment] != temp:
                raise ValueError(f"Conflicting readings for {device} at {moment} (row {number})")
            issues.append([number, f"Duplicate reading for {device}"])
            duplicates += 1
            continue
        readings[device][moment] = temp
    if not readings and not issues:
        raise ValueError("No sensor readings found")

    events = []
    timeline = {}
    for device, samples in sorted(readings.items()):
        timeline[device] = []
        previous = start = None
        alerted = False
        for moment, value in sorted(samples.items()):
            timeline[device].append([moment.isoformat(), value])
            if previous and (moment - previous).total_seconds() > max_gap * 60:
                events.append((device, "gap", previous.isoformat(), moment.isoformat()))
                start = None
            if value <= threshold:
                start = None
            elif start is None:
                start, alerted = moment, False
            elif not alerted and (moment - start).total_seconds() >= duration * 60:
                events.append((device, "warm", start.isoformat(), moment.isoformat()))
                alerted = True
            previous = moment
    return dict(events=events, duplicates=duplicates, invalid=invalid, readings=timeline, issues=issues)


def report(rows, threshold=7, duration=10, max_gap=6):
    """Return the compact event summary used by the command line."""
    result = analyze(rows, threshold, duration, max_gap)
    return {key: result[key] for key in ("events", "duplicates", "invalid")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    parser.add_argument("--threshold", type=float, default=7, help="Temperature in degrees Celsius")
    parser.add_argument("--duration", type=float, default=10, help="Minutes above the threshold")
    parser.add_argument("--max-gap", type=float, default=6, help="Longest allowed interval in minutes")
    args = parser.parse_args()
    try:
        with open(args.csv_file, encoding="utf-8-sig", newline="") as stream:
            summary = report(csv.DictReader(stream, strict=True), args.threshold, args.duration, args.max_gap)
        print(json.dumps(summary, indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

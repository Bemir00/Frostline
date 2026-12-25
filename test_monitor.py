import csv
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from dashboard import build
from monitor import analyze, report


def reading(minute, temp=8, device="A"):
    return {"device":device, "timestamp":f"2026-01-01T10:{minute:02}:00Z", "temp_c":temp}


class MonitorTest(unittest.TestCase):
    def test_out_of_order(self):
        events = report([reading(i) for i in [10, 0, 5, 15]])["events"]
        self.assertEqual([e[1] for e in events], ["warm"])

    def test_gap_resets(self):
        events = report([reading(i) for i in [0, 5, 15, 20]])["events"]
        self.assertEqual([e[1] for e in events], ["gap"])

    def test_devices_separate(self):
        events = report([reading(0), reading(5), reading(10, device="B")])["events"]
        self.assertFalse(events)

    def test_threshold(self):
        self.assertFalse(report([reading(0), reading(5, 7), reading(10)])["events"])

    def test_duplicate(self):
        self.assertEqual(report([reading(0), reading(0)])["duplicates"], 1)

    def test_bad_rows(self):
        self.assertEqual(report([{}, reading(0, "NaN"), reading(5, "inf")])["invalid"], 3)

    def test_conflict(self):
        with self.assertRaises(ValueError):
            report([reading(0), reading(0, 9)])

    def test_timezone(self):
        other = dict(reading(0), timestamp="2026-01-01T13:00:00+03:00")
        self.assertEqual(report([reading(0), other])["duplicates"], 1)

    def test_bad_offset_cannot_bridge_a_gap(self):
        broken = dict(reading(5), timestamp="2026-01-01T11:07:00+00:62")
        result = report([reading(0), broken, reading(10)])
        self.assertEqual(result["invalid"], 1)
        self.assertEqual([event[1] for event in result["events"]], ["gap"])

    def test_dashboard_treats_device_names_as_data(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "log.csv"
            source.write_text("device,timestamp,temp_c\n</script>,2026-01-01T10:00:00Z,5\n",
                              encoding="utf-8")
            page = build(source, threshold=9)
            self.assertNotIn("<!--DATA-->", page)
            self.assertIn(r"\u003c/script>", page)
            self.assertIn('"threshold": 9', page)

    def test_exact_gap_and_duration_are_inclusive(self):
        events = report([reading(i) for i in [0, 6, 10, 15, 20]])["events"]
        self.assertEqual(events, [
            ("A", "warm", "2026-01-01T10:00:00+00:00", "2026-01-01T10:10:00+00:00")
        ])

    def test_rearm_after_cooling_and_gap(self):
        rows = [reading(i, 7 if i == 15 else 8) for i in [0, 5, 10, 15, 20, 25, 30, 37, 42, 47]]
        events = report(rows)["events"]
        self.assertEqual([e[1] for e in events], ["warm", "warm", "gap", "warm"])
        self.assertEqual(events[-1][2], "2026-01-01T10:37:00+00:00")

    def test_analysis_preserves_order_and_source_positions(self):
        rows = [reading(5), reading(0), reading(0), reading(6, "NaN"),
                dict(reading(7), timestamp="2026-01-01T10:07:00"), None]
        result = analyze(rows)
        self.assertEqual(result["readings"], {"A": [
            ["2026-01-01T10:00:00+00:00", 8.0], ["2026-01-01T10:05:00+00:00", 8.0]
        ]})
        self.assertEqual([line for line, reason in result["issues"]], [4, 5, 6, 7])
        self.assertEqual(result["invalid"], 3)
        self.assertEqual(result["duplicates"], 1)

    def test_reject_empty_and_broken_csv(self):
        for data in ["", "device,timestamp,temp_c\n", "device,timestamp\nA,B\n",
                     "device,timestamp,temp_c,temp_c\nA,B,3,4\n"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                analyze(csv.DictReader(StringIO(data)))

    def test_invalid_parameters(self):
        for options in [{"threshold": float("nan")}, {"duration": 0}, {"max_gap": -1},
                        {"duration": True}, {"max_gap": "six"}, {"max_gap": float("inf")}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                analyze([reading(0)], **options)

    def test_demo_coolers(self):
        path = Path(__file__).parent / "data" / "coolers.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            result = analyze(csv.DictReader(stream, strict=True))
        self.assertEqual([len(samples) for samples in result["readings"].values()], [49, 46, 45, 49])
        self.assertEqual([(device, kind) for device, kind, *_ in result["events"]], [
            ("Cooler 01", "warm"), ("Cooler 01", "warm"), ("Cooler 02", "gap"),
            ("Cooler 02", "warm"), ("Cooler 03", "gap")
        ])
        self.assertEqual((result["duplicates"], result["invalid"]), (2, 2))

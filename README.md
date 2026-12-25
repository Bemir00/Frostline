# Frostline

Frostline replays refrigerator sensor logs and answers two questions. When did a device stay above a temperature limit long enough to trigger an alert? When did missing readings break the evidence for that alert?

![Four cooler temperature traces with three heat alerts and two gaps](preview.png)

## Run the sample

Open **report.html** in a browser for the interactive example. To regenerate it, run these commands from this folder with Python 3.10 or later. No packages, network connection or web server are required.

```sh
python -m unittest -v
python dashboard.py
python monitor.py data/coolers.csv
```

The last command prints a compact JSON summary. The HTML report adds a per-device chart, a chronological reading list, an event log and a file issues list. **Export JSON** includes the entire analysis, even when one device is selected.

## Walk through an alert

Select **Cooler 01**. The first reading above 7 °C occurs at 08:35 UTC. The device is still warm at 08:40 and 08:45. The 08:45 reading confirms the ten-minute alert. The event's elapsed time measures the interval from the first high reading to confirmation. It does not measure the whole warm period.

Select **Cooler 02**. The chart breaks between 09:30 and 09:50. Even though both readings are warm, the twenty-minute gap interrupts the timer. A separate period starting at 11:10 triggers an alert at 11:20.

| Sample check | Expected |
| --- | ---: |
| Input records across four devices | 193 |
| Unique valid readings | 189 |
| Duplicate readings | 2 |
| Invalid readings | 2 |
| Heat alerts | 3 |
| Data gaps | 2 |

## Analyze another file

Use UTF-8 CSV with unique column names. A temperature must be a finite number in Celsius. Supply an explicit time zone with each timestamp.

```csv
device,timestamp,temp_c
Fridge A,2026-12-01T08:00:00Z,8.1
Fridge A,2026-12-01T09:05:00+01:00,8.2
Fridge A,2026-12-01T08:10:00Z,8.0
```

```sh
python dashboard.py sample.csv --threshold 7 --duration 10 --max-gap 6 --output small.html
```

Both time settings are in minutes. The included smaller file exercises a duplicate, a gap and an invalid reading.

## How it works

1. `monitor.py` normalizes timestamps to UTC and groups measurements by device and instant. Equal duplicates count once. Conflicting temperatures at the same instant stop the analysis. Unusable rows appear in **File issues** with their logical record numbers, counting the header as record 1.
2. Sort each device's readings by time. A gap **longer than** six minutes creates a gap event and resets the timer. An interval of exactly six minutes is allowed.
3. A reading **above** 7 °C starts a warm period. At or below the threshold the period ends. The first qualifying sample at least ten minutes after the start triggers a single alert. Further high samples cannot repeat it until a reset.
4. `dashboard.py` embeds the result in `template.html` to produce an offline snapshot. Editing the input requires regenerating the report. The Python scan uses O(n) memory and at most O(n log n) time for sorting.

The sample is synthetic and the limits are illustrative. This is a batch analysis tool. A gap becomes visible when a later sample arrives. A device that stops transmitting at the end of the file cannot be diagnosed from this log alone. Keep reports containing private device IDs local.

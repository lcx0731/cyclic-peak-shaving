"""Prepare and read the CC BY 4.0 appliance measurements from UCI dataset 374."""

import argparse
import csv
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

SOURCE = "https://archive.ics.uci.edu/static/public/374/appliances+energy+prediction.zip"
DIGEST = "2fccf354445d886e7917620b0195db1f3e3e34d5a067a93b844694a4c561255a"
HEADER = ["hour"] + [f"wh_{m:02d}" for m in range(0, 60, 10)]


def group_hours(samples):
    """Group ascending ten-minute labels into complete clock hours."""
    start, chunk = None, []
    for index, (time, wh) in enumerate(samples):
        if start is None:
            start = time
            if start.minute or start.second or start.microsecond:
                raise ValueError("the first hour is incomplete")
        if time != start + timedelta(minutes=10 * index) or wh < 0:
            raise ValueError(f"invalid time or energy at sample {index}")
        chunk.append(wh)
        if len(chunk) == 6:
            yield [time.replace(minute=0).isoformat(sep=" "), *chunk]
            chunk = []
    # A partial trailing hour has no like-for-like hourly comparison.


def prepare(archive: Path, output: Path):
    raw = archive.read_bytes()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("wrong source archive or checksum mismatch")
    with ZipFile(BytesIO(raw)) as z, z.open("energydata_complete.csv") as stream:
        rows = csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig"))
        readings = [(datetime.fromisoformat(r["date"]), int(r["Appliances"])) for r in rows]
    hours = list(group_hours(readings))
    if len(readings) != 19735 or len(hours) != 3289:
        raise ValueError("unexpected coverage in the UCI archive")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(hours)


def load(path: Path):
    """Return start time and average watts at both resolutions for the same hours."""
    fine, hourly = [], []
    start = None
    with path.open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        if next(rows, None) != HEADER:
            raise ValueError("unexpected columns")
        for index, row in enumerate(rows):
            if len(row) != 7:
                raise ValueError("each hour requires six energy readings")
            time = datetime.fromisoformat(row[0])
            start = start or time
            wh = [int(value) for value in row[1:]]
            if time != start + timedelta(hours=index) or min(wh) < 0:
                raise ValueError(f"invalid hour {index}")
            fine.extend(6 * value for value in wh)
            hourly.append(sum(wh))
    if start is None or start.minute or start.second or start.microsecond:
        raise ValueError("expected complete hours")
    return start, tuple(fine), tuple(hourly)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.output)
